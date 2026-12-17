from __future__ import annotations

from dataclasses import dataclass, field
import re

from zhiyienv.core.schema_core import (
    make_blind_spot,
    make_consumer,
    make_launch_edge,
    make_provider,
    normalize_snippet,
)

_COMMENT_OR_STR_RE = re.compile(
    r"""(?P<str>'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`)|(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)"""
)
_DEFAULT_OP_RE = re.compile(r"^\s*(?:\?\?|\|\|)\s*")
_QUOTED_LIT_RE = re.compile(r"""^(['"])((?:\\.|(?!\1).)*)\1""")
_SIMPLE_LIT_RE = re.compile(r"^(true|false|null|undefined|-?\d+(?:\.\d+)?)\b")
_DESTRUCTURE_RE = re.compile(
    r"\{([^{}]*)\}\s*(?::[^=\n]+)?=\s*(?:process\.env|import\.meta\.env)\b"
)
_TOKEN_SCAN_RE = re.compile(
    r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`|[(){}\[\]]"""
)
_ARG_SCAN_RE = re.compile(
    r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`|[(){}\[\],]"""
)
_SPAWN_CALL_RE = re.compile(
    r"(?<!function\s)\b(?:spawn|spawnSync|execFile|execFileSync)\s*\("
)
_RESIDUAL_ENV_RE = re.compile(r"\b(?:process\.env|import\.meta\.env)\b")
_KV_RE = re.compile(
    r"^\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1\s*:\s*(.+)$", re.DOTALL
)
_RUNNERS = frozenset({"node", "python", "python3", "bash", "sh", "tsx", "ts-node"})
_ATTR_SUB_PATTERNS = (
    ("process_env_attr", re.compile(r"\bprocess\.env\.([A-Za-z_][A-Za-z0-9_]*)\b")),
    (
        "process_env_subscript",
        re.compile(r"""\bprocess\.env\[\s*(['"`])([A-Za-z0-9_.:-]+)\1\s*\]"""),
    ),
    ("import_meta_env", re.compile(r"\bimport\.meta\.env\.([A-Za-z_][A-Za-z0-9_]*)\b")),
)


@dataclass
class _ScanState:
    file_path: str
    content: str
    stripped: str
    raw_lines: list[str]
    consumers: list[dict] = field(default_factory=list)
    providers: list[dict] = field(default_factory=list)
    launch_edges: list[dict] = field(default_factory=list)
    blind_spots: list[dict] = field(default_factory=list)
    claimed: list[tuple[int, int]] = field(default_factory=list)
    ordinals: dict[tuple[str, str, str], int] = field(default_factory=dict)


def _strip_comments(content: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        if match.group("str") is not None:
            return match.group(0)
        return re.sub(r"[^\n]", " ", match.group(0))

    return _COMMENT_OR_STR_RE.sub(_repl, content)


def _line_at(content: str, offset: int) -> int:
    return content.count("\n", 0, offset) + 1


def _norm_line(lines: list[str], line_no: int) -> str:
    if 1 <= line_no <= len(lines):
        return normalize_snippet(lines[line_no - 1])
    return ""


def _next_ordinal(
    ordinals: dict[tuple[str, str, str], int], fact_type: str, kind: str, key: str
) -> int:
    token = (fact_type, kind, key)
    idx = ordinals.get(token, 0)
    ordinals[token] = idx + 1
    return idx


def _is_claimed(start: int, end: int, claimed: list[tuple[int, int]]) -> bool:
    for c_start, c_end in claimed:
        if start < c_end and end > c_start:
            return True
    return False


def _detect_default(tail: str) -> tuple[bool, str | None]:
    op_match = _DEFAULT_OP_RE.match(tail)
    if not op_match:
        return False, None
    rest = tail[op_match.end() :]
    q_match = _QUOTED_LIT_RE.match(rest)
    if q_match:
        return True, q_match.group(2)
    s_match = _SIMPLE_LIT_RE.match(rest)
    if s_match:
        return True, s_match.group(1)
    return True, None


def _extract_attr_and_sub(state: _ScanState) -> None:
    scope_id = f"file:{state.file_path}"
    for kind, pattern in _ATTR_SUB_PATTERNS:
        key_group = 2 if kind == "process_env_subscript" else 1
        for match in pattern.finditer(state.stripped):
            if _is_claimed(match.start(), match.end(), state.claimed):
                continue
            key = match.group(key_group)
            line = _line_at(state.stripped, match.start())
            has_def, def_val = _detect_default(state.stripped[match.end() :])
            ord_ = _next_ordinal(state.ordinals, "consumer", kind, key)
            state.consumers.append(make_consumer(
                key=key, kind=kind, file_path=state.file_path, line=line,
                scope_id=scope_id, enclosing_qualname="<module>", ordinal=ord_,
                norm_snippet=_norm_line(state.raw_lines, line),
                had_default=has_def, default=def_val,
            ))
            state.claimed.append((match.start(), match.end()))


def _parse_destructure_items(body: str) -> list[tuple[str, bool, str | None]]:
    items: list[tuple[str, bool, str | None]] = []
    for raw in _split_top_level_args(body):
        lhs, sep, rhs = raw.strip().partition("=")
        key = lhs.split(":", 1)[0].strip()
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
            continue
        if sep:
            items.append((key, True, _detect_default("?? " + rhs)[1]))
        else:
            items.append((key, False, None))
    return items


def _extract_destructured(state: _ScanState) -> None:
    scope_id = f"file:{state.file_path}"
    for match in _DESTRUCTURE_RE.finditer(state.stripped):
        line = _line_at(state.stripped, match.start())
        snippet = _norm_line(state.raw_lines, line)
        for key, has_def, def_val in _parse_destructure_items(match.group(1)):
            ord_ = _next_ordinal(state.ordinals, "consumer", "process_env_destructure", key)
            state.consumers.append(make_consumer(
                key=key, kind="process_env_destructure", file_path=state.file_path,
                line=line, scope_id=scope_id, enclosing_qualname="<module>",
                ordinal=ord_, norm_snippet=snippet, had_default=has_def, default=def_val,
            ))
        state.claimed.append((match.start(), match.end()))


def _extract_balanced(
    text: str, open_idx: int, open_ch: str, close_ch: str
) -> tuple[str, int] | None:
    depth = 0
    for match in _TOKEN_SCAN_RE.finditer(text, open_idx):
        tok = match.group(0)
        if tok == open_ch:
            depth += 1
            continue
        if tok == close_ch:
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : match.start()], match.end()
    return None


def _split_top_level_args(text: str) -> list[str]:
    parts: list[str] = []
    depth, start = 0, 0
    for match in _ARG_SCAN_RE.finditer(text):
        tok = match.group(0)
        if tok in ("(", "{", "["):
            depth += 1
            continue
        if tok in (")", "}", "]"):
            depth = max(0, depth - 1)
            continue
        if depth == 0 and tok == ",":
            parts.append(text[start : match.start()].strip())
            start = match.end()
    parts.append(text[start:].strip())
    return parts


def _resolve_spawn_target(args: list[str]) -> tuple[str, str]:
    raw0 = args[0].strip()
    cmd_m = _QUOTED_LIT_RE.match(raw0)
    if not cmd_m:
        return "dynamic_target", raw0
    cmd = cmd_m.group(2)
    if cmd.startswith(("./", "../")):
        return "repo_target", cmd
    if cmd in _RUNNERS and len(args) > 1:
        sub_m = re.match(r"^\[\s*(['\"])([^'\"-]+[^'\"]*)\1", args[1])
        if sub_m:
            return "repo_target", sub_m.group(2)
    return "external_binary", cmd


def _extract_spawn_env(state: _ScanState, opts_arg: str, scope_id: str, line: int) -> bool:
    env_m = re.search(r"\benv\s*:", opts_arg)
    if not env_m:
        return True
    after = opts_arg[env_m.end() :].lstrip()
    snip = _norm_line(state.raw_lines, line)
    if not after.startswith("{"):
        ord_ = _next_ordinal(state.ordinals, "blind_spot", "indirect_spawn_env", "env")
        state.blind_spots.append(make_blind_spot(
            rule_id="indirect_spawn_env", scope_id=scope_id, file_path=state.file_path, line=line,
            enclosing_qualname="<module>", ordinal=ord_, detail="Indirect env passed to spawn/execFile", norm_snippet=snip,
        ))
        return False
    body = bal[0] if (bal := _extract_balanced(after, 0, "{", "}")) else ""
    for item in _split_top_level_args(body):
        kv = _KV_RE.match(item)
        if not kv:
            continue
        key, val = kv.group(2), kv.group(3).strip().strip("'\"`")
        ord_ = _next_ordinal(state.ordinals, "provider", "spawn_env", key)
        state.providers.append(make_provider(
            key=key, default=val, kind="spawn_env", file_path=state.file_path, line=line,
            scope_id=scope_id, enclosing_qualname="<module>", ordinal=ord_, norm_snippet=snip,
        ))
    return "...process.env" in body


def _process_spawn_call(state: _ScanState, match: re.Match[str]) -> None:
    bal = _extract_balanced(state.stripped, match.end() - 1, "(", ")")
    if not bal:
        return
    args = _split_top_level_args(bal[0])
    line = _line_at(state.stripped, match.start())
    scope_id = f"call:{state.file_path}:{line}"
    target_kind, target = _resolve_spawn_target(args)
    opts_arg = next((a for a in args[1:] if a.startswith("{")), "")
    inherits_env = _extract_spawn_env(state, opts_arg, scope_id, line)
    ord_ = _next_ordinal(state.ordinals, "launch_edge", target_kind, target)
    state.launch_edges.append(make_launch_edge(
        target_ref=target, target_kind=target_kind, file_path=state.file_path,
        line=line, source_scope=scope_id, enclosing_qualname="<module>",
        ordinal=ord_, inherits_env=inherits_env,
        norm_snippet=_norm_line(state.raw_lines, line),
    ))
    for pm in re.finditer(r"\bprocess\.env\b", opts_arg):
        offset = match.end() + bal[0].find(opts_arg) + pm.start()
        state.claimed.append((offset, offset + len("process.env")))


def _extract_spawns(state: _ScanState) -> None:
    for match in _SPAWN_CALL_RE.finditer(state.stripped):
        _process_spawn_call(state, match)


def _extract_residual_taint(state: _ScanState) -> None:
    scope_id = f"file:{state.file_path}"
    for match in _RESIDUAL_ENV_RE.finditer(state.stripped):
        if _is_claimed(match.start(), match.end(), state.claimed):
            continue
        line = _line_at(state.stripped, match.start())
        ord_ = _next_ordinal(
            state.ordinals, "blind_spot", "residual_env_taint", match.group(0)
        )
        state.blind_spots.append(make_blind_spot(
            rule_id="residual_env_taint", scope_id=scope_id, file_path=state.file_path,
            line=line, enclosing_qualname="<module>", ordinal=ord_,
            detail="Unproven env reference", norm_snippet=_norm_line(state.raw_lines, line),
        ))


def extract_js_ts_env(file_path: str, content: str) -> dict:
    stripped = _strip_comments(content)
    state = _ScanState(
        file_path=file_path,
        content=content,
        stripped=stripped,
        raw_lines=content.splitlines(),
    )
    _extract_destructured(state)
    _extract_attr_and_sub(state)
    _extract_spawns(state)
    _extract_residual_taint(state)
    return {
        "consumers": state.consumers,
        "providers": state.providers,
        "launch_edges": state.launch_edges,
        "blind_spots": state.blind_spots,
    }
