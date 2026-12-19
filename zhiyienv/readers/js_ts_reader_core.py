from __future__ import annotations

import re

from zhiyienv.core import schema_core

_STRIP_RE: re.Pattern[str] = re.compile(
    r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*[\s\S]*?\*/)'
)
_MEMBER_RE: re.Pattern[str] = re.compile(
    r"\b(process\.env|import\.meta\.env)\.([A-Za-z_][A-Za-z0-9_]*)\b"
)
_SUBSCRIPT_RE: re.Pattern[str] = re.compile(
    r"""\b(process\.env|import\.meta\.env)\[\s*(['"])([A-Za-z0-9_.-]+)\2\s*\]"""
)
_DESTRUCT_RE: re.Pattern[str] = re.compile(
    r"\b(?:const|let|var)\s*\{([^}]*)\}\s*=\s*(process\.env|import\.meta\.env)\s*;?"
)
_SPAWN_RE: re.Pattern[str] = re.compile(
    r"\bspawn\s*\(\s*([^,\n]+),[\s\S]*?env\s*:\s*\{([^}]*)\}[\s\S]*?\)"
)
_SPAWN_KEY_RE: re.Pattern[str] = re.compile(
    r"(?:^|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s*:"
)
_RESIDUAL_RE: re.Pattern[str] = re.compile(r"\b(process\.env|import\.meta\.env)\b")
_IDENT_RE: re.Pattern[str] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EXTERNAL_CMDS: frozenset[str] = frozenset(
    {"git", "cargo", "bwrap", "docker", "curl", "ssh"}
)


def _validate_inputs(file_path: str, content: str) -> None:
    if not isinstance(file_path, str) or not file_path:
        raise ValueError("file_path must be a non-empty str")
    if not isinstance(content, str):
        raise ValueError("content must be a str")


def _strip_comments(content: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith("//"):
            return " " * len(token)
        if token.startswith("/*"):
            return re.sub(r"[^\n]", " ", token)
        return token

    return _STRIP_RE.sub(_replace, content)


def _line_at(stripped: str, pos: int) -> int:
    return stripped[:pos].count("\n") + 1


def _is_consumed(start: int, end: int, consumed_spans: list[tuple[int, int]]) -> bool:
    for cs, ce in consumed_spans:
        if start < ce and cs < end:
            return True
    return False


def _next_ordinal(ordinals: dict, file_path: str, kind: str, key: str) -> int:
    ord_key = ("boundary_consumers", "env_var", file_path, "<module>", kind, key)
    count = ordinals.get(ord_key, 0)
    ordinals[ord_key] = count + 1
    return count


_SRC_MAP: dict[str, tuple[str, str]] = {
    "process.env": ("app_runtime", "process_env"),
    "import.meta.env": ("frontend_build", "import_meta_env"),
}


def _add_consumer(
    state: dict, file_path: str, kind: str, boundary: str, key: str,
    line: int, norm_snippet: str, metadata: dict,
) -> None:
    ordinal = _next_ordinal(state["ordinals"], file_path, kind, key)
    fact = schema_core.make_boundary_fact(
        "boundary_consumers", "env_var", key, boundary, kind, file_path,
        "<module>", line, norm_snippet, origin="static", ordinal=ordinal, metadata=metadata,
    )
    state["consumers"].append(fact)


def _scan_member_and_subscript(stripped: str, file_path: str, state: dict) -> None:
    meta = {"had_default": None, "required": None}
    for match in _MEMBER_RE.finditer(stripped):
        boundary, prefix = _SRC_MAP[match.group(1)]
        state["consumed_spans"].append((match.start(), match.end()))
        snippet = schema_core.normalize_snippet(match.group(0))
        _add_consumer(
            state, file_path, f"{prefix}_member", boundary, match.group(2),
            _line_at(stripped, match.start()), snippet, meta,
        )
    for match in _SUBSCRIPT_RE.finditer(stripped):
        boundary, prefix = _SRC_MAP[match.group(1)]
        state["consumed_spans"].append((match.start(), match.end()))
        snippet = schema_core.normalize_snippet(match.group(0))
        _add_consumer(
            state, file_path, f"{prefix}_subscript", boundary, match.group(3),
            _line_at(stripped, match.start()), snippet, meta,
        )


def _parse_destructure_fields(body: str) -> list[tuple[str, bool]]:
    fields: list[tuple[str, bool]] = []
    for raw_part in body.split(","):
        part = raw_part.strip()
        if not part or part.startswith("..."):
            continue
        has_default = "=" in part
        left = part.split("=", 1)[0].split(":", 1)[0].strip()
        if _IDENT_RE.match(left):
            fields.append((left, has_default))
    return fields


def _scan_destructuring(stripped: str, file_path: str, state: dict) -> None:
    for match in _DESTRUCT_RE.finditer(stripped):
        body, src = match.group(1), match.group(2)
        state["consumed_spans"].append((match.start(), match.end()))
        boundary, prefix = _SRC_MAP[src]
        snippet = schema_core.normalize_snippet(match.group(0))
        line = _line_at(stripped, match.start())
        for key, has_default in _parse_destructure_fields(body):
            meta = {"had_default": True if has_default else None, "required": None}
            _add_consumer(state, file_path, f"{prefix}_destructure", boundary, key, line, snippet, meta)


def _resolve_spawn_boundary(cmd: str) -> str:
    cleaned = cmd.strip().strip("'\"`")
    if cleaned in _EXTERNAL_CMDS:
        return "external_process"
    return "child_process:js_spawn"


def _scan_spawn_providers(stripped: str, file_path: str, state: dict) -> None:
    for match in _SPAWN_RE.finditer(stripped):
        cmd, env_body = match.group(1), match.group(2)
        boundary = _resolve_spawn_boundary(cmd)
        snippet = schema_core.normalize_snippet(match.group(0))
        line = _line_at(stripped, match.start())
        body_start = match.start(2)
        for spread in re.finditer(r"\.\.\.\s*process\.env\b", env_body):
            state["consumed_spans"].append((body_start + spread.start(), body_start + spread.end()))
        for key in _SPAWN_KEY_RE.findall(env_body):
            fact = schema_core.make_boundary_fact(
                "boundary_providers", "env_var", key, boundary, "js_spawn_env",
                file_path, "<module>", line, snippet, origin="static", ordinal=0,
                metadata={"spawn_fn": "spawn"},
            )
            state["providers"].append(fact)


def _residual_snippet(stripped: str, start: int, end: int) -> str:
    if stripped[end : end + 1] == "[":
        close_idx = stripped.find("]", end)
        if close_idx != -1:
            return schema_core.normalize_snippet(stripped[start : close_idx + 1])
    line_start = stripped.rfind("\n", 0, start) + 1
    line_end = stripped.find("\n", end)
    if line_end == -1:
        line_end = len(stripped)
    return schema_core.normalize_snippet(stripped[line_start:line_end])


def _scan_residual_taint(stripped: str, file_path: str, state: dict) -> None:
    for match in _RESIDUAL_RE.finditer(stripped):
        if _is_consumed(match.start(), match.end(), state["consumed_spans"]):
            continue
        src = match.group(1)
        boundary = "app_runtime" if src == "process.env" else "frontend_build"
        snippet = _residual_snippet(stripped, match.start(), match.end())
        spot = schema_core.make_blind_spot(
            contract_kind="env_var",
            rule_id="residual_env_taint",
            file_path=file_path,
            enclosing_qualname="<module>",
            line=_line_at(stripped, match.start()),
            norm_snippet=snippet,
            boundary=boundary,
            detail=f"Unproven env reference: {snippet}",
        )
        state["blind_spots"].append(spot)


def extract_js_ts_env(file_path: str, content: str) -> dict:
    _validate_inputs(file_path, content)
    stripped = _strip_comments(content)
    state: dict = {
        "consumers": [],
        "providers": [],
        "blind_spots": [],
        "consumed_spans": [],
        "ordinals": {},
    }
    _scan_destructuring(stripped, file_path, state)
    _scan_member_and_subscript(stripped, file_path, state)
    _scan_spawn_providers(stripped, file_path, state)
    _scan_residual_taint(stripped, file_path, state)
    return {
        "consumers": state["consumers"],
        "providers": state["providers"],
        "blind_spots": state["blind_spots"],
        "parse_error": None,
    }
