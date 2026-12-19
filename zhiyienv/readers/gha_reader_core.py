from __future__ import annotations

import re

from zhiyienv.core import schema_core
from zhiyienv.readers import yaml_subset_core

_GHA_EXPR_RE = re.compile(r"\$\{\{\s*(secrets|vars)\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_EXPR_KIND_MAP: dict[str, str] = {"secrets": "gha_secret", "vars": "gha_var"}


def _validate_workflow_inputs(file_path: str, content: str) -> None:
    if not all((isinstance(file_path, str), file_path)):
        raise ValueError("file_path must be a non-empty str")
    if not isinstance(content, str):
        raise ValueError("content must be a str")


def _extract_env_block(
    env_map: object,
    file_path: str,
    enclosing_qualname: str,
    yaml_prefix: str,
    line_map: dict,
    out: list[dict],
) -> None:
    if not isinstance(env_map, dict):
        return
    for key, val in env_map.items():
        if not isinstance(key, str) or not key:
            continue
        line_no = line_map.get(f"{yaml_prefix}.{key}", line_map.get(yaml_prefix, 0))
        val_str = "" if val is None else str(val)
        norm = schema_core.normalize_snippet(f"{key}: {val_str}")
        out.append(schema_core.make_boundary_fact(
            "boundary_providers", "env_var", key, "ci_workflow", "gha_env",
            file_path, enclosing_qualname, line_no, norm,
        ))


def _collect_step_env_providers(
    job_name: str, job_obj: dict, line_map: dict, file_path: str, out: list[dict]
) -> None:
    steps = job_obj.get("steps")
    if not isinstance(steps, list):
        return
    for idx, step in enumerate(steps):
        if isinstance(step, dict):
            _extract_env_block(
                step.get("env"), file_path, f"jobs.{job_name}.steps.{idx}",
                f"jobs.{job_name}.steps.{idx}.env", line_map, out,
            )


def _collect_env_providers(data: object, line_map: dict, file_path: str) -> list[dict]:
    out: list[dict] = []
    if not isinstance(data, dict):
        return out
    _extract_env_block(data.get("env"), file_path, "workflow.env", "env", line_map, out)
    jobs = data.get("jobs")
    if isinstance(jobs, dict):
        for job_name, job_obj in jobs.items():
            if isinstance(job_obj, dict):
                _extract_env_block(
                    job_obj.get("env"), file_path, f"jobs.{job_name}.env",
                    f"jobs.{job_name}.env", line_map, out,
                )
                _collect_step_env_providers(str(job_name), job_obj, line_map, file_path, out)
    return out


def _scan_str_expressions(
    text: str, path: str, line_map: dict, file_path: str, seen: dict, out: list[dict]
) -> None:
    qualname = path or "workflow"
    line_no = line_map.get(path, 0)
    norm = schema_core.normalize_snippet(text)
    for m in _GHA_EXPR_RE.finditer(text):
        kind = _EXPR_KIND_MAP[m.group(1)]
        key = m.group(2)
        sig = (qualname, kind, key)
        ordinal = seen.get(sig, 0)
        seen[sig] = ordinal + 1
        out.append(schema_core.make_boundary_fact(
            "boundary_consumers", "env_var", key, "ci_workflow", kind,
            file_path, qualname, line_no, norm, ordinal=ordinal,
        ))


def _collect_expr_consumers(
    node: object,
    line_map: dict,
    file_path: str,
    path: str = "",
    seen: dict | None = None,
    out: list[dict] | None = None,
) -> list[dict]:
    if out is None:
        seen, out = {}, []
    if isinstance(node, str):
        _scan_str_expressions(node, path, line_map, file_path, seen, out)  # type: ignore[arg-type]
        return out
    pairs = node.items() if isinstance(node, dict) else (enumerate(node) if isinstance(node, list) else ())
    for k, v in pairs:
        _collect_expr_consumers(v, line_map, file_path, f"{path}.{k}".lstrip("."), seen, out)
    return out


def extract_gha_workflow(file_path: str, content: str) -> dict:
    _validate_workflow_inputs(file_path, content)
    parsed = yaml_subset_core.parse_yaml_subset(
        content, file_path, contract_kind="env_var", boundary="ci_workflow"
    )
    providers = _collect_env_providers(parsed["data"], parsed["line_map"], file_path)
    consumers = _collect_expr_consumers(parsed["data"], parsed["line_map"], file_path)
    return {
        "consumers": consumers,
        "providers": providers,
        "blind_spots": list(parsed["blind_spots"]),
    }
