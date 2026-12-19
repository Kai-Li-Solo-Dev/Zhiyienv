from __future__ import annotations

import re

from zhiyienv.core import schema_core

_STRIP_RE: re.Pattern[str] = re.compile(
    r'("(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/)'
)
_ENV_CALL_RE: re.Pattern[str] = re.compile(
    r'(?:std::)?env::(var|var_os)\(\s*"([^"]+)"\s*\)'
)
_ENV_MACRO_RE: re.Pattern[str] = re.compile(
    r'(?<![a-zA-Z0-9_])(option_env|env)!\(\s*"([^"]+)"\s*\)'
)
_CMD_NEW_RE: re.Pattern[str] = re.compile(r"Command::new\(([^)]+)\)")
_CMD_ENV_RE: re.Pattern[str] = re.compile(r'\.env\(\s*"([^"]+)"\s*,[^)]*\)')
_RESIDUAL_RE: re.Pattern[str] = re.compile(
    r"(?:std::)?env::(?:var|var_os|vars|vars_os)\([^)]*\)"
)
_CHILD_CMDS: frozenset[str] = frozenset({"python", "python3", "node", "sh", "bash"})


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


def _add_consumer(
    state: dict,
    file_path: str,
    kind: str,
    key: str,
    line: int,
    norm_snippet: str,
    metadata: dict,
) -> None:
    ordinal = _next_ordinal(state["ordinals"], file_path, kind, key)
    fact = schema_core.make_boundary_fact(
        domain_type="boundary_consumers",
        contract_kind="env_var",
        key=key,
        boundary="app_runtime",
        kind=kind,
        file_path=file_path,
        enclosing_qualname="<module>",
        line=line,
        norm_snippet=norm_snippet,
        origin="static",
        ordinal=ordinal,
        metadata=metadata,
    )
    state["consumers"].append(fact)


def _scan_env_calls(stripped: str, file_path: str, state: dict) -> None:
    for match in _ENV_CALL_RE.finditer(stripped):
        fn_name, key = match.group(1), match.group(2)
        state["consumed_spans"].append((match.start(), match.end()))
        kind = "rust_env_var" if fn_name == "var" else "rust_env_var_os"
        snippet = schema_core.normalize_snippet(match.group(0))
        _add_consumer(
            state,
            file_path,
            kind,
            key,
            _line_at(stripped, match.start()),
            snippet,
            {"had_default": False},
        )


def _scan_env_macros(stripped: str, file_path: str, state: dict) -> None:
    for match in _ENV_MACRO_RE.finditer(stripped):
        macro_name, key = match.group(1), match.group(2)
        state["consumed_spans"].append((match.start(), match.end()))
        is_opt = macro_name == "option_env"
        kind = "rust_option_env_macro" if is_opt else "rust_env_macro"
        snippet = schema_core.normalize_snippet(match.group(0))
        _add_consumer(
            state,
            file_path,
            kind,
            key,
            _line_at(stripped, match.start()),
            snippet,
            {"had_default": is_opt},
        )


def _resolve_command_boundary(cmd_arg: str) -> str:
    arg = cmd_arg.strip()
    if len(arg) >= 2 and arg[0] == '"' and arg[-1] == '"':
        inner = arg[1:-1]
        if inner in _CHILD_CMDS:
            return f"child_process:{inner}"
    return "external_process"


def _scan_command_providers(stripped: str, file_path: str, state: dict) -> None:
    for cmd_match in _CMD_NEW_RE.finditer(stripped):
        boundary = _resolve_command_boundary(cmd_match.group(1))
        stmt_end = stripped.find(";", cmd_match.end())
        stmt_end = len(stripped) if stmt_end == -1 else stmt_end
        stmt_text = stripped[cmd_match.start() : stmt_end]
        for env_match in _CMD_ENV_RE.finditer(stmt_text):
            snippet = schema_core.normalize_snippet(stmt_text[: env_match.end()])
            line = _line_at(stripped, cmd_match.start() + env_match.start())
            fact = schema_core.make_boundary_fact(
                "boundary_providers", "env_var", env_match.group(1), boundary,
                "rust_command_env", file_path, "<module>", line, snippet,
                origin="static", ordinal=0, metadata={"spawn_fn": "Command::new"},
            )
            state["providers"].append(fact)


def _scan_residual_taint(stripped: str, file_path: str, state: dict) -> None:
    for match in _RESIDUAL_RE.finditer(stripped):
        if _is_consumed(match.start(), match.end(), state["consumed_spans"]):
            continue
        snippet = schema_core.normalize_snippet(match.group(0))
        spot = schema_core.make_blind_spot(
            contract_kind="env_var",
            rule_id="residual_env_taint",
            file_path=file_path,
            enclosing_qualname="<module>",
            line=_line_at(stripped, match.start()),
            norm_snippet=snippet,
            boundary="app_runtime",
            detail=f"Unproven env reference: {snippet}",
        )
        state["blind_spots"].append(spot)


def extract_rust_env(file_path: str, content: str) -> dict:
    _validate_inputs(file_path, content)
    stripped = _strip_comments(content)
    state: dict = {
        "consumers": [],
        "providers": [],
        "blind_spots": [],
        "consumed_spans": [],
        "ordinals": {},
    }
    _scan_env_calls(stripped, file_path, state)
    _scan_env_macros(stripped, file_path, state)
    _scan_command_providers(stripped, file_path, state)
    _scan_residual_taint(stripped, file_path, state)
    return {
        "consumers": state["consumers"],
        "providers": state["providers"],
        "blind_spots": state["blind_spots"],
        "parse_error": None,
    }
