"""Dockerfile and Docker Compose environment extraction (Layer 1, zero I/O)."""

from __future__ import annotations

import json
import re
import shlex

from zhiyienv.core.schema_core import (
    make_consumer,
    make_launch_edge,
    make_provider,
    normalize_snippet,
)
from zhiyienv.readers.yaml_subset_core import parse_yaml_subset

_INTERP_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?[-+?])([^}]*))?\}")


def _next_ordinal(
    counters: dict[tuple[str, str, str, str], int],
    fact_type: str, qualname: str, kind: str, key: str,
) -> int:
    bucket = (fact_type, qualname, kind, key)
    val = counters.get(bucket, 0)
    counters[bucket] = val + 1
    return val


def _strip_quotes(value: str) -> str:
    s = value.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    return s


def _join_dockerfile_lines(content: str) -> list[tuple[int, str]]:
    results: list[tuple[int, str]] = []
    start_line = 0
    buf: list[str] = []
    for idx, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if stripped[:1] in ("", "#"):
            continue
        if start_line == 0:
            start_line = idx
        if raw.rstrip().endswith("\\"):
            buf.append(raw.rstrip()[:-1].strip())
            continue
        buf.append(stripped)
        results.append((start_line, " ".join(buf).strip()))
        start_line = 0
        buf = []
    if buf:
        results.append((start_line, " ".join(buf).strip()))
    return results


def _parse_kv_pairs(rest: str, allow_multi: bool) -> list[tuple[str, str | None]]:
    try:
        tokens = shlex.split(rest, posix=True)
    except ValueError:
        tokens = rest.split()
    if allow_multi:
        if len(tokens) > 1:
            if "=" not in tokens[0]:
                return [(tokens[0], _strip_quotes(" ".join(tokens[1:])))]
    pairs: list[tuple[str, str | None]] = []
    for tok in tokens:
        k, sep, v = tok.partition("=")
        pairs.append((k, (None, _strip_quotes(v))[bool(sep)]))
    return pairs


def _parse_cmd_tokens(raw_value: object) -> list[str]:
    if isinstance(raw_value, list):
        return list(map(str, raw_value))
    if not raw_value:
        return []
    text = str(raw_value).strip()
    try:
        parsed = json.loads(text) if text.startswith("[") else None
        if isinstance(parsed, list):
            return list(map(str, parsed))
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


def _resolve_command_target(tokens: list[str]) -> tuple[str, str]:
    if not tokens:
        return ("", "")
    head = tokens[0].rsplit("/", 1)[-1]
    is_rt = head.split(".", 1)[0].rstrip("0123456789") in ("python", "node")
    flag = (tokens + [""])[1]
    if is_rt:
        rt_map = {
            "-m": ("repo_target", f"{(tokens + [''])[2].replace('.', '/')}.py"),
            "-c": ("dynamic_target", " ".join(tokens)),
        }
        if flag in rt_map:
            return rt_map[flag]
        if flag[:1] not in ("", "-"):
            return ("repo_target", flag.removeprefix("./"))
    if any((tokens[0].startswith("./"), tokens[0].endswith((".py", ".js", ".ts", ".sh")))):
        return ("repo_target", tokens[0].removeprefix("./"))
    return ("external_binary", head)


def _extract_dockerfile_instruction(
    file_path: str, scope_id: str, line_no: int, text: str,
    counters: dict, providers: list[dict], launch_edges: list[dict],
) -> None:
    parts = text.split(None, 1)
    kw, rest, norm = parts[0].upper(), (parts + [""])[1].strip(), normalize_snippet(text)
    if kw in ("ARG", "ENV"):
        kind = ("dockerfile_env", "dockerfile_arg")[kw == "ARG"]
        for name, val in _parse_kv_pairs(rest, allow_multi=(kw == "ENV")):
            providers.append(make_provider(
                key=name, scope_id=scope_id, kind=kind, file_path=file_path,
                enclosing_qualname="dockerfile", line=line_no, norm_snippet=norm,
                default=val, ordinal=_next_ordinal(counters, "provider", "dockerfile", kind, name),
            ))
    elif kw in ("CMD", "ENTRYPOINT"):
        target_kind, target_ref = _resolve_command_target(_parse_cmd_tokens(rest))
        if target_ref:
            launch_edges.append(make_launch_edge(
                source_scope=scope_id, target_kind=target_kind, target_ref=target_ref,
                file_path=file_path, enclosing_qualname="dockerfile", line=line_no,
                norm_snippet=norm, inherits_env=True,
                ordinal=_next_ordinal(counters, "launch_edge", "dockerfile", target_kind, target_ref),
            ))


def extract_dockerfile(file_path: str, content: str) -> dict:
    scope_id = f"dockerfile:{file_path}"
    providers: list[dict] = []
    launch_edges: list[dict] = []
    counters: dict = {}
    for line_no, text in _join_dockerfile_lines(content):
        _extract_dockerfile_instruction(
            file_path, scope_id, line_no, text, counters, providers, launch_edges
        )
    return {
        "providers": providers,
        "consumers": [],
        "launch_edges": launch_edges,
        "blind_spots": [],
    }


def _line_for(line_map: dict[str, int], path: str, default: int = 1) -> int:
    val = line_map.get(path)
    if isinstance(val, int) and val > 0:
        return val
    return default


def _collect_interpolations(
    value: object, path: str, file_path: str, scope_id: str, qualname: str,
    line_map: dict[str, int], default_line: int, counters: dict, consumers: list[dict],
) -> None:
    items: object = ()
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = enumerate(value)
    for k, v in items:
        child_path = (f"{path}.{k}", f"{path}[{k}]")[isinstance(value, list)]
        _collect_interpolations(v, child_path, file_path, scope_id, qualname, line_map, default_line, counters, consumers)
    if isinstance(value, str):
        line, norm = _line_for(line_map, path, default_line), normalize_snippet(value)
        for match in _INTERP_RE.finditer(value):
            key, had_default = match.group(1), match.group(2) in (":-", "-")
            consumers.append(make_consumer(
                key=key, scope_id=scope_id, kind="compose_interpolation", file_path=file_path,
                enclosing_qualname=qualname, line=line, norm_snippet=norm, had_default=had_default,
                default=(None, match.group(3))[had_default],
                ordinal=_next_ordinal(counters, "consumer", qualname, "compose_interpolation", key),
            ))


def _extract_env_entries(
    env_val: object, file_path: str, scope_id: str, qualname: str, svc_path: str,
    line_map: dict[str, int], svc_line: int, counters: dict, providers: list[dict], consumers: list[dict],
) -> None:
    entries: object = ()
    if isinstance(env_val, dict):
        entries = map(lambda kv: (f"{svc_path}.environment.{kv[0]}", str(kv[0]), f"{kv[0]}={('', kv[1])[kv[1] is not None]}", (None, str(kv[1]))[kv[1] is not None], True), env_val.items())
    elif isinstance(env_val, list):
        entries = map(lambda ix: (f"{svc_path}.environment[{ix[0]}]", str(ix[1]).strip().partition("=")[0].strip(), str(ix[1]).strip(), (None, _strip_quotes(str(ix[1]).strip().partition("=")[2]))["=" in str(ix[1])], "=" in str(ix[1])), enumerate(env_val))
    for path, name, snippet, default_val, has_eq in entries:
        if not name:
            continue
        line, norm = _line_for(line_map, path, svc_line), normalize_snippet(snippet)
        providers.append(make_provider(
            key=name, scope_id=scope_id, kind="compose_environment", file_path=file_path,
            enclosing_qualname=qualname, line=line, norm_snippet=norm, default=default_val,
            ordinal=_next_ordinal(counters, "provider", qualname, "compose_environment", name),
        ))
        if not has_eq:
            consumers.append(make_consumer(
                key=name, scope_id=scope_id, kind="compose_passthrough", file_path=file_path,
                enclosing_qualname=qualname, line=line, norm_snippet=norm, had_default=False,
                default=None, ordinal=_next_ordinal(counters, "consumer", qualname, "compose_passthrough", name),
            ))


def _extract_env_files(
    env_file: object, file_path: str, scope_id: str, qualname: str, svc_path: str,
    line_map: dict[str, int], svc_line: int, counters: dict, launch_edges: list[dict],
) -> None:
    items = (([], [env_file])[bool(env_file)], env_file)[isinstance(env_file, list)]
    for idx, item in enumerate(items):
        if not item:
            continue
        raw_path = item.get("path", "") if isinstance(item, dict) else str(item)
        norm_path = raw_path.strip().replace("\\", "/").removeprefix("./")
        if not norm_path:
            continue
        line = _line_for(line_map, f"{svc_path}.env_file[{idx}]", _line_for(line_map, f"{svc_path}.env_file", svc_line))
        launch_edges.append(make_launch_edge(
            source_scope=f"dotenv:{norm_path}", target_kind="repo_target", target_ref=scope_id,
            file_path=file_path, enclosing_qualname=qualname, line=line,
            norm_snippet=normalize_snippet(f"env_file: {raw_path}"), inherits_env=True,
            ordinal=_next_ordinal(counters, "launch_edge", qualname, "repo_target", scope_id),
        ))


def _extract_service_commands(
    service: dict, file_path: str, scope_id: str, qualname: str, svc_path: str,
    line_map: dict[str, int], svc_line: int, counters: dict, launch_edges: list[dict],
) -> None:
    for key in ("entrypoint", "command"):
        raw = service.get(key)
        if raw is None:
            continue
        target_kind, target_ref = _resolve_command_target(_parse_cmd_tokens(raw))
        if not target_ref:
            continue
        line = _line_for(line_map, f"{svc_path}.{key}", svc_line)
        launch_edges.append(make_launch_edge(
            source_scope=scope_id, target_kind=target_kind, target_ref=target_ref,
            file_path=file_path, enclosing_qualname=qualname, line=line,
            norm_snippet=normalize_snippet(f"{key}: {raw}"), inherits_env=True,
            ordinal=_next_ordinal(counters, "launch_edge", qualname, target_kind, target_ref),
        ))


def _extract_compose_service(
    svc_name: str, service: dict, file_path: str, line_map: dict[str, int],
    counters: dict, providers: list[dict], consumers: list[dict], launch_edges: list[dict],
) -> None:
    scope_id = f"compose:{file_path}#{svc_name}"
    qualname = f"service.{svc_name}"
    svc_path = f"services.{svc_name}"
    svc_line = _line_for(line_map, svc_path, 1)
    _extract_env_entries(service.get("environment"), file_path, scope_id, qualname, svc_path, line_map, svc_line, counters, providers, consumers)
    _collect_interpolations(service, svc_path, file_path, scope_id, qualname, line_map, svc_line, counters, consumers)
    _extract_env_files(service.get("env_file"), file_path, scope_id, qualname, svc_path, line_map, svc_line, counters, launch_edges)
    _extract_service_commands(service, file_path, scope_id, qualname, svc_path, line_map, svc_line, counters, launch_edges)


def extract_compose(file_path: str, content: str) -> dict:
    parsed = parse_yaml_subset(content, file_path, scope_id=f"compose:{file_path}")
    data = parsed.get("data", {})
    line_map = parsed.get("line_map", {})
    blind_spots = list(parsed.get("blind_spots", ()))
    providers: list[dict] = []
    consumers: list[dict] = []
    launch_edges: list[dict] = []
    counters: dict = {}
    services = data.get("services") if isinstance(data, dict) else None
    if isinstance(services, dict):
        for svc_name, svc_body in services.items():
            if isinstance(svc_body, dict):
                _extract_compose_service(str(svc_name), svc_body, file_path, line_map, counters, providers, consumers, launch_edges)
    return {
        "providers": providers,
        "consumers": consumers,
        "launch_edges": launch_edges,
        "blind_spots": blind_spots,
    }
