from __future__ import annotations

import re

from zhiyienv.core import schema_core
from zhiyienv.readers import yaml_subset_core

_ENV_PAIR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)=("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\S*)')
_COMPOSE_INTERP_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?-)(.*?))?\}")
_INFRA_IMAGES: frozenset[str] = frozenset({
    "postgres", "redis", "mysql", "mariadb", "mongo", "mongodb",
    "rabbitmq", "kafka", "minio", "nginx", "mailhog", "mailpit",
    "localstack", "elasticsearch", "traefik", "caddy",
})


def _validate_reader_inputs(file_path: object, content: object) -> None:
    if not all((isinstance(file_path, str), file_path)):
        raise ValueError("file_path must be a non-empty str")
    if not isinstance(content, str):
        raise ValueError("content must be a str")


def _join_dockerfile_lines(content: str) -> list[tuple[int, str]]:
    logical: list[tuple[int, str]] = []
    buf, start_no = "", 0
    for idx, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if not buf:
            if stripped[:1] in ("", "#"):
                continue
            start_no = idx
        if stripped.endswith("\\"):
            buf += stripped[:-1].rstrip() + " "
        else:
            logical.append((start_no, (buf + stripped).strip()))
            buf = ""
    if buf.strip():
        logical.append((start_no, buf.strip()))
    return logical


def _parse_from_stage(rest: str, stage_idx: int) -> tuple[str, int]:
    m = re.search(r"\s+AS\s+(\S+)", rest, re.IGNORECASE)
    stage = f"stage:{m.group(1)}" if m else f"stage:{stage_idx}"
    return stage, stage_idx + 1


def _parse_arg_provider(rest: str, file_path: str, stage: str, line_no: int) -> dict | None:
    token = rest.strip().split()[0] if rest.strip() else ""
    if not token:
        return None
    key, has_eq, default = token.partition("=")
    if not key:
        return None
    return schema_core.make_boundary_fact(
        "boundary_providers", "env_var", key, "container_build", "dockerfile_arg",
        file_path, stage, line_no, schema_core.normalize_snippet(f"ARG {rest}"),
        metadata={"has_default": bool(has_eq), "default": default if has_eq else None},
    )


def _parse_env_pairs(rest: str) -> list[tuple[str, str]]:
    stripped = rest.strip()
    if not stripped:
        return []
    first = stripped.split(None, 1)[0]
    if "=" not in first:
        parts = stripped.split(None, 1)
        return [(parts[0], parts[1].strip("\"'") if len(parts) > 1 else "")]
    return [(k, v.strip("\"'")) for k, v in _ENV_PAIR_RE.findall(stripped)]


def _parse_env_providers(rest: str, file_path: str, stage: str, line_no: int) -> list[dict]:
    out: list[dict] = []
    norm = schema_core.normalize_snippet(f"ENV {rest}")
    for key, val in _parse_env_pairs(rest):
        out.append(schema_core.make_boundary_fact(
            "boundary_providers", "env_var", key, "app_runtime", "dockerfile_env",
            file_path, stage, line_no, norm,
            metadata={"has_default": True, "default": val},
        ))
    return out


def extract_dockerfile(file_path: str, content: str) -> dict:
    _validate_reader_inputs(file_path, content)
    providers: list[dict] = []
    stage, stage_idx = "stage:0", 0
    for line_no, line_text in _join_dockerfile_lines(content):
        parts = line_text.split(None, 1)
        instr, rest = parts[0].upper(), " ".join(parts[1:])
        if instr == "FROM":
            stage, stage_idx = _parse_from_stage(rest, stage_idx)
            continue
        if instr == "ARG":
            fact = _parse_arg_provider(rest, file_path, stage, line_no)
            if fact is not None:
                providers.append(fact)
        if instr == "ENV":
            providers.extend(_parse_env_providers(rest, file_path, stage, line_no))
    return {"consumers": [], "providers": providers, "blind_spots": []}


def _classify_service_boundary(svc_obj: dict) -> str:
    image = svc_obj.get("image")
    if not isinstance(image, str) or not image:
        return "app_runtime"
    base = image.rsplit("/", 1)[-1].split("@", 1)[0].split(":", 1)[0].lower()
    return "third_party_service" if base in _INFRA_IMAGES else "app_runtime"


def _extract_interpolations(
    val_str: str, file_path: str, qualname: str, line_no: int, norm_snippet: str
) -> list[dict]:
    out: list[dict] = []
    for m in _COMPOSE_INTERP_RE.finditer(val_str):
        has_def = m.group(2) is not None
        out.append(schema_core.make_boundary_fact(
            "boundary_consumers", "env_var", m.group(1), "host_env", "compose_interpolation",
            file_path, qualname, line_no, norm_snippet,
            metadata={"had_default": has_def, "default": m.group(3) if has_def else None},
        ))
    return out


def _make_compose_provider(
    key: str, boundary: str, file_path: str, qualname: str, line_no: int,
    norm_snippet: str, val: str | None = None,
) -> dict:
    return schema_core.make_boundary_fact(
        "boundary_providers", "env_var", key, boundary, "compose_environment",
        file_path, qualname, line_no, norm_snippet,
        metadata={"has_default": val is not None, "default": val},
    )


def _extract_env_list(
    items: list, svc_name: str, boundary: str, line_map: dict, file_path: str
) -> tuple[list[dict], list[dict]]:
    providers: list[dict] = []
    consumers: list[dict] = []
    qualname = f"services.{svc_name}"
    base_line = line_map.get(f"{qualname}.environment", line_map.get(qualname, 0))
    for idx, item in enumerate(items):
        if not isinstance(item, str) or not item.strip():
            continue
        line_no = line_map.get(f"{qualname}.environment.{idx}", base_line)
        norm = schema_core.normalize_snippet(item)
        key, has_eq, val = item.strip().partition("=")
        if key:
            def_val = {True: val, False: None}[bool(has_eq)]
            providers.append(_make_compose_provider(key, boundary, file_path, qualname, line_no, norm, def_val))
        if has_eq:
            consumers.extend(_extract_interpolations(val, file_path, qualname, line_no, norm))
    return providers, consumers


def _extract_env_map(
    env_map: dict, svc_name: str, boundary: str, line_map: dict, file_path: str
) -> tuple[list[dict], list[dict]]:
    providers: list[dict] = []
    consumers: list[dict] = []
    qualname = f"services.{svc_name}"
    base_line = line_map.get(f"{qualname}.environment", line_map.get(qualname, 0))
    for key, val in env_map.items():
        if not isinstance(key, str) or not key:
            continue
        line_no = line_map.get(f"{qualname}.environment.{key}", base_line)
        val_str = "" if val is None else str(val)
        norm = schema_core.normalize_snippet(f"{key}: {val_str}")
        def_val = {True: None, False: val_str}[val is None]
        providers.append(_make_compose_provider(key, boundary, file_path, qualname, line_no, norm, def_val))
        consumers.extend(_extract_interpolations(val_str, file_path, qualname, line_no, norm))
    return providers, consumers


def _extract_service_env(
    svc_name: str, svc_obj: dict, line_map: dict, file_path: str
) -> tuple[list[dict], list[dict]]:
    env = svc_obj.get("environment")
    boundary = _classify_service_boundary(svc_obj)
    if isinstance(env, list):
        return _extract_env_list(env, svc_name, boundary, line_map, file_path)
    if isinstance(env, dict):
        return _extract_env_map(env, svc_name, boundary, line_map, file_path)
    return [], []


def extract_compose(file_path: str, content: str) -> dict:
    _validate_reader_inputs(file_path, content)
    parsed = yaml_subset_core.parse_yaml_subset(
        content, file_path, contract_kind="env_var", boundary="app_runtime"
    )
    consumers: list[dict] = []
    providers: list[dict] = []
    data = parsed["data"]
    services = data.get("services") if isinstance(data, dict) else None
    if isinstance(services, dict):
        for svc_name, svc_obj in services.items():
            if isinstance(svc_obj, dict):
                p_list, c_list = _extract_service_env(str(svc_name), svc_obj, parsed["line_map"], file_path)
                providers.extend(p_list)
                consumers.extend(c_list)
    return {"consumers": consumers, "providers": providers, "blind_spots": list(parsed["blind_spots"])}
