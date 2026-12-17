"""Pure Python reader for GitHub Actions workflow YAML files."""

from __future__ import annotations

import re

from zhiyienv.core.schema_core import (
    make_blind_spot,
    make_consumer,
    make_launch_edge,
    make_provider,
    normalize_snippet,
)
from zhiyienv.readers.yaml_subset_core import parse_yaml_subset

_SKIP_LINE_RE = re.compile(r"^\s*(?:#|$)")
_EXPR_RE = re.compile(r"\$\{\{\s*(secrets|vars)\.([A-Za-z0-9_]+)\s*\}\}")
_DYNAMIC_RE = re.compile(r"(?:\$[A-Za-z_{]|\beval\b|\bexec\b|\b(?:ba)?sh\s+-c\b)")
_KNOWN_BINARIES = frozenset({
    "gh", "git", "curl", "docker", "pip", "pip3", "npm", "npx", "node",
    "zhiyi", "bwrap", "uv", "ruff", "mypy", "make", "go", "rustc", "jq",
    "aws", "gcloud", "kubectl", "helm", "terraform",
})


def _next_ordinal(seen: dict, key_tuple: tuple) -> int:
    val = seen.get(key_tuple, 0)
    seen[key_tuple] = val + 1
    return val


def _lookup_line(line_map: dict[str, int], *paths: str, default: int = 1) -> int:
    for path in paths:
        if path in line_map:
            return line_map[path]
    return default


def _classify_cargo_cmd(tokens: list[str]) -> list[tuple[str, str]]:
    if len(tokens) >= 2 and tokens[1] in {"build", "test", "run", "check"}:
        return [("repo_target", "cargo_build"), ("external_binary", "cargo")]
    return [("external_binary", "cargo")]


def _classify_python_cmd(tokens: list[str]) -> list[tuple[str, str]]:
    if len(tokens) >= 3 and tokens[1] == "-m":
        mod = tokens[2]
        if mod in {"pytest", "unittest"}:
            return [("repo_target", "repo:root")]
        return [("repo_target", f"{mod.replace('.', '/')}.py")]
    if len(tokens) >= 2 and not tokens[1].startswith("-"):
        return [("repo_target", tokens[1])]
    return []


def _classify_run_line(line: str) -> tuple[list[tuple[str, str]], bool]:
    if _SKIP_LINE_RE.match(line):
        return [], False
    stripped = line.strip()
    is_dynamic = bool(_DYNAMIC_RE.search(stripped))
    tokens = stripped.split()
    cmd = tokens[0].rsplit("/", 1)[-1]
    if cmd in {"pytest", "unittest"}:
        return [("repo_target", "repo:root")], is_dynamic
    if cmd in {"python", "python3"}:
        return _classify_python_cmd(tokens), is_dynamic
    if cmd == "cargo":
        return _classify_cargo_cmd(tokens), is_dynamic
    if cmd in _KNOWN_BINARIES:
        return [("external_binary", cmd)], is_dynamic
    return [], is_dynamic


def _process_step_run(
    run_val: str, step_scope: str, step_qual: str, file_path: str, line_no: int, has_env: bool, ctx: dict
) -> None:
    matched_any, saw_dynamic = False, False
    for raw_line in run_val.splitlines():
        targets, is_dyn = _classify_run_line(raw_line)
        saw_dynamic |= is_dyn
        for target_kind, target_ref in targets:
            matched_any = True
            ctx["launch_edges"].append(make_launch_edge(
                source_scope=step_scope, target_kind=target_kind, target_ref=target_ref,
                file_path=file_path, enclosing_qualname=step_qual, line=line_no,
                norm_snippet=normalize_snippet(raw_line.strip()), inherits_env=True,
                ordinal=_next_ordinal(ctx["seen"], ("launch_edge", step_qual, target_kind, target_ref)),
            ))
    if has_env and (saw_dynamic or not matched_any):
        ctx["blind_spots"].append(make_blind_spot(
            rule_id="dynamic_launch_target", scope_id=step_scope, file_path=file_path,
            enclosing_qualname=step_qual, line=line_no, norm_snippet=normalize_snippet(run_val),
            detail="Unrecognized or dynamic run command with env:",
            ordinal=_next_ordinal(ctx["seen"], ("blind_spot", step_qual, "dynamic_launch_target", step_scope)),
        ))


def _scan_expr_string(
    text: str, scope_id: str, qual: str, file_path: str, line_no: int, ctx: dict
) -> None:
    for match in _EXPR_RE.finditer(text):
        ns, key = match.group(1), match.group(2)
        kind = "gha_secret" if ns == "secrets" else "gha_var"
        ctx["consumers"].append(make_consumer(
            key=key, scope_id=scope_id, kind=kind,
            file_path=file_path, enclosing_qualname=qual, line=line_no,
            norm_snippet=normalize_snippet(match.group(0)),
            ordinal=_next_ordinal(ctx["seen"], ("consumer", qual, kind, key)),
        ))


def _extract_expr_consumers(
    obj: object, scope_id: str, qual: str, file_path: str, line_map: dict[str, int], prefix: str, ctx: dict
) -> None:
    if isinstance(obj, str):
        _scan_expr_string(obj, scope_id, qual, file_path, _lookup_line(line_map, prefix), ctx)
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            child = f"{prefix}.{k}".lstrip(".")
            _extract_expr_consumers(v, scope_id, qual, file_path, line_map, child, ctx)
        return
    if isinstance(obj, list):
        for idx, item in enumerate(obj):
            _extract_expr_consumers(item, scope_id, qual, file_path, line_map, f"{prefix}[{idx}]", ctx)


def _extract_env_providers(
    env_obj: object, scope_id: str, qual: str, file_path: str, line_map: dict[str, int], prefix: str, ctx: dict
) -> None:
    if not isinstance(env_obj, dict):
        return
    for k, v in env_obj.items():
        val_str = "" if v is None else str(v)
        line_no = _lookup_line(line_map, f"{prefix}.{k}", prefix)
        ctx["providers"].append(make_provider(
            key=str(k), scope_id=scope_id, kind="gha_env",
            file_path=file_path, enclosing_qualname=qual, line=line_no,
            norm_snippet=normalize_snippet(f"{k}: {val_str}"), default=val_str,
            ordinal=_next_ordinal(ctx["seen"], ("provider", qual, "gha_env", str(k))),
        ))


def _process_step(
    step: object, idx: int, job_scope: str, job_qual: str, file_path: str, line_map: dict[str, int], job_prefix: str, ctx: dict
) -> None:
    if not isinstance(step, dict):
        return
    step_scope, step_qual, step_prefix = f"{job_scope}.step.{idx}", f"{job_qual}.step.{idx}", f"{job_prefix}.steps[{idx}]"
    ctx["launch_edges"].append(make_launch_edge(
        source_scope=job_scope, target_kind="repo_target", target_ref=step_scope, file_path=file_path,
        enclosing_qualname=job_qual, line=_lookup_line(line_map, step_prefix, job_prefix),
        norm_snippet=step_qual, inherits_env=True, ordinal=_next_ordinal(ctx["seen"], ("launch_edge", job_qual, "repo_target", step_scope)),
    ))
    _extract_env_providers(step.get("env"), step_scope, step_qual, file_path, line_map, f"{step_prefix}.env", ctx)
    _extract_expr_consumers(step, step_scope, step_qual, file_path, line_map, step_prefix, ctx)
    uses_val = step.get("uses")
    if isinstance(uses_val, str):
        ref = uses_val.strip()
        ctx["launch_edges"].append(make_launch_edge(
            source_scope=step_scope, target_kind="external_binary", target_ref=ref,
            file_path=file_path, enclosing_qualname=step_qual, line=_lookup_line(line_map, f"{step_prefix}.uses", step_prefix),
            norm_snippet=f"uses: {ref}", inherits_env=True, ordinal=_next_ordinal(ctx["seen"], ("launch_edge", step_qual, "external_binary", ref)),
        ))
    run_val = step.get("run")
    if isinstance(run_val, str):
        has_env = isinstance(step.get("env"), dict) and bool(step.get("env"))
        _process_step_run(run_val, step_scope, step_qual, file_path, _lookup_line(line_map, f"{step_prefix}.run", step_prefix), has_env, ctx)


def _process_job(
    job_id: str, job_obj: object, wf_scope: str, file_path: str, line_map: dict[str, int], ctx: dict
) -> None:
    if not isinstance(job_obj, dict):
        return
    job_scope = f"gha:{file_path}#job.{job_id}"
    job_qual = f"job.{job_id}"
    job_prefix = f"jobs.{job_id}"
    ctx["launch_edges"].append(make_launch_edge(
        source_scope=wf_scope, target_kind="repo_target", target_ref=job_scope,
        file_path=file_path, enclosing_qualname="workflow", line=_lookup_line(line_map, job_prefix),
        norm_snippet=job_qual, inherits_env=True, ordinal=_next_ordinal(ctx["seen"], ("launch_edge", "workflow", "repo_target", job_scope)),
    ))
    _extract_env_providers(job_obj.get("env"), job_scope, job_qual, file_path, line_map, f"{job_prefix}.env", ctx)
    job_meta = dict(job_obj)
    job_meta.pop("steps", None)
    _extract_expr_consumers(job_meta, job_scope, job_qual, file_path, line_map, job_prefix, ctx)
    steps = job_obj.get("steps")
    if isinstance(steps, list):
        for idx, step in enumerate(steps):
            _process_step(step, idx, job_scope, job_qual, file_path, line_map, job_prefix, ctx)


def extract_gha_workflow(file_path: str, content: str) -> dict:
    wf_scope = f"gha:{file_path}#workflow"
    parsed = parse_yaml_subset(content, file_path, scope_id=wf_scope)
    data = parsed.get("data")
    line_map = parsed.get("line_map", {})
    ctx = {"providers": [], "consumers": [], "launch_edges": [], "blind_spots": list(parsed.get("blind_spots", ())), "seen": {}}
    if not isinstance(data, dict):
        return {"consumers": ctx["consumers"], "providers": ctx["providers"], "launch_edges": ctx["launch_edges"], "blind_spots": ctx["blind_spots"]}
    _extract_env_providers(data.get("env"), wf_scope, "workflow", file_path, line_map, "env", ctx)
    wf_meta = dict(data)
    wf_meta.pop("jobs", None)
    _extract_expr_consumers(wf_meta, wf_scope, "workflow", file_path, line_map, "", ctx)
    jobs = data.get("jobs")
    if isinstance(jobs, dict):
        for job_id, job_obj in jobs.items():
            _process_job(str(job_id), job_obj, wf_scope, file_path, line_map, ctx)
    return {"consumers": ctx["consumers"], "providers": ctx["providers"], "launch_edges": ctx["launch_edges"], "blind_spots": ctx["blind_spots"]}
