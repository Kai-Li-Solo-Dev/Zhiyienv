"""Pure-Python fail-closed YAML subset reader (zero I/O, stdlib re only)."""

from __future__ import annotations

import re

from zhiyienv.core.schema_core import make_blind_spot, normalize_snippet

_VAR_EXPR_RE = re.compile(r"\$\{\{.*?\}\}|\$\{.*?\}")
_QUOTED_STR_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\'\'|[^\'])*\'')
_DOUBLE_QUOTED_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_SINGLE_QUOTED_RE = re.compile(r"'(?:\'\'|[^\'])*'")
_COMMENT_SCAN_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\'\'|[^\'])*\'|(^|\s)#.*$')
_BLOCK_HEADER_RE = re.compile(r"(?:^|\s|:)[|>][+-]?\s*$")
_SEQ_LINE_RE = re.compile(r"^-(?:\s|$)")
_KV_RE = re.compile(r'^("(?:\\.|[^"\\])*"|\'(?:\'\'|[^\'])*\'|[^:\'"]+):(?:\s+(.*)|\s*)$')
_FLOW_ITEM_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\'\'|[^\'])*\'|[^,]+')
_FOLD_NEWLINE_RE = re.compile(r"(?<!\n)\n(?!\n)")
_BLOCK_INDICATORS = ("|", "|-", "|+", ">", ">-", ">+")
_CONSTRUCT_PATTERNS = (
    (re.compile(r"^\s*---(?:\s|$)"), "multi_doc_separator"),
    (re.compile(r"(?:^|\s)<<\s*:"), "merge_key"),
    (re.compile(r"(?:^|[\s\[,])&[A-Za-z_][A-Za-z0-9_-]*"), "yaml_anchor"),
    (re.compile(r"(?:^|[\s\[,])\*[A-Za-z_][A-Za-z0-9_-]*"), "yaml_alias"),
    (re.compile(r"[{}]"), "flow_mapping"),
)


def _strip_comment(line: str) -> str:
    for match in _COMMENT_SCAN_RE.finditer(line):
        if match.group(1) is not None:
            return line[: match.start()].rstrip()
    return line


def _strip_quotes_and_vars(line: str) -> str:
    return _QUOTED_STR_RE.sub("", _VAR_EXPR_RE.sub("", line))


def _has_nested_flow_seq(text: str) -> bool:
    depth = 0
    for ch in text:
        if ch == "[":
            depth += 1
            if depth >= 2:
                return True
        elif ch == "]":
            depth = max(0, depth - 1)
    return False


def _check_line_constructs(cleaned: str) -> str | None:
    for pattern, detail in _CONSTRUCT_PATTERNS:
        if pattern.search(cleaned):
            return detail
    if _has_nested_flow_seq(cleaned):
        return "nested_flow_sequence"
    return None


def _is_block_scalar_header(cleaned: str) -> bool:
    return bool(_BLOCK_HEADER_RE.search(cleaned))


def _make_blind_spot_record(
    file_path: str, scope_id: str, line_no: int, raw_line: str, detail: str, ordinal: int
) -> dict:
    return make_blind_spot(
        rule_id="yaml_unsupported_construct",
        scope_id=scope_id,
        file_path=file_path,
        enclosing_qualname=scope_id,
        line=line_no,
        norm_snippet=normalize_snippet(raw_line),
        detail=detail,
        ordinal=ordinal,
    )


def _record_spot(
    spots: list[dict], file_path: str, scope_id: str, line_no: int, raw_line: str, detail: str | None
) -> None:
    if detail:
        spots.append(_make_blind_spot_record(file_path, scope_id, line_no, raw_line, detail, len(spots)))


def _in_active_block(block_indent: int | None, line_indent: int, stripped: str) -> bool:
    return block_indent is not None and (not stripped or line_indent > block_indent)


def detect_unsupported_yaml(content: str, file_path: str, scope_id: str = "yaml") -> list[dict]:
    spots: list[dict] = []
    block_indent: int | None = None
    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        stripped = raw_line.strip()
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if _in_active_block(block_indent, indent, stripped):
            if "export " in raw_line:
                _record_spot(spots, file_path, scope_id, line_no, raw_line, "block_scalar_export")
            continue
        block_indent = None
        cleaned = _strip_quotes_and_vars(_strip_comment(raw_line))
        if not cleaned.strip():
            continue
        if _is_block_scalar_header(cleaned):
            block_indent = indent
            continue
        _record_spot(spots, file_path, scope_id, line_no, raw_line, _check_line_constructs(cleaned))
    return spots


def _unquote_scalar(val: str) -> str:
    s = val.strip()
    if _DOUBLE_QUOTED_RE.fullmatch(s):
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if _SINGLE_QUOTED_RE.fullmatch(s):
        return s[1:-1].replace("''", "'")
    return s


def _parse_flow_seq(val: str) -> list[str]:
    inner = val.strip()[1:-1].strip()
    if not inner:
        return []
    return [_unquote_scalar(part) for part in _FLOW_ITEM_RE.findall(inner) if part.strip()]


def _join_block_lines(lines: list[str], fold: bool) -> str:
    joined = "\n".join(lines)
    if not fold:
        return joined
    return _FOLD_NEWLINE_RE.sub(" ", joined)


def _apply_block_chomp(text: str, chomp: str, has_lines: bool) -> str:
    if not has_lines:
        return ""
    if chomp == "-":
        return text.rstrip("\n")
    if chomp == "+":
        return f"{text}\n"
    stripped = text.rstrip("\n")
    return f"{stripped}\n" if stripped else ""


def _scan_block_lines(lines: list[str], start_idx: int, parent_indent: int) -> tuple[list[str], int]:
    collected: list[str] = []
    content_indent: int | None = None
    idx = start_idx
    while idx < len(lines):
        raw = lines[idx]
        if not raw.strip():
            collected.append("")
            idx += 1
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent <= parent_indent:
            break
        if content_indent is None:
            content_indent = indent
        collected.append(raw[content_indent:])
        idx += 1
    return collected, idx


def _collect_block_scalar(
    lines: list[str], start_idx: int, parent_indent: int, indicator: str
) -> tuple[str, int]:
    fold = indicator.startswith(">")
    chomp = indicator[1:] if len(indicator) > 1 else ""
    collected, next_idx = _scan_block_lines(lines, start_idx, parent_indent)
    joined = _join_block_lines(collected, fold)
    return _apply_block_chomp(joined, chomp, bool(collected)), next_idx


def _split_kv(text: str) -> tuple[str, str] | None:
    match = _KV_RE.match(text)
    if not match:
        return None
    return _unquote_scalar(match.group(1)), (match.group(2) or "").strip()


def _next_content_idx(lines: list[str], start_idx: int) -> int:
    idx = start_idx
    while idx < len(lines):
        stripped = lines[idx].strip()
        if stripped and not stripped.startswith("#"):
            return idx
        idx += 1
    return idx


def _has_nested_child(lines: list[str], next_idx: int, parent_indent: int) -> bool:
    if next_idx >= len(lines):
        return False
    stripped = lines[next_idx].lstrip(" ")
    indent = len(lines[next_idx]) - len(stripped)
    if _SEQ_LINE_RE.match(stripped):
        return indent >= parent_indent
    return indent > parent_indent


def _parse_value(
    lines: list[str], idx: int, indent: int, val_str: str, line_map: dict[str, int], path: str
) -> tuple[object, int]:
    if val_str in _BLOCK_INDICATORS:
        return _collect_block_scalar(lines, idx + 1, indent, val_str)
    if val_str.startswith("[") and val_str.endswith("]"):
        return _parse_flow_seq(val_str), idx + 1
    if val_str:
        return _unquote_scalar(val_str), idx + 1
    child_idx = _next_content_idx(lines, idx + 1)
    if _has_nested_child(lines, child_idx, indent):
        child_indent = len(lines[child_idx]) - len(lines[child_idx].lstrip(" "))
        return _parse_node(lines, child_idx, child_indent, line_map, path)
    return None, idx + 1


def _parse_mapping(
    lines: list[str], start_idx: int, indent: int, line_map: dict[str, int], prefix: str
) -> tuple[dict, int]:
    result: dict[str, object] = {}
    idx = start_idx
    while (idx := _next_content_idx(lines, idx)) < len(lines):
        raw = lines[idx]
        cur_indent = len(raw) - len(raw.lstrip(" "))
        if cur_indent < indent:
            break
        cleaned = _strip_comment(raw).strip()
        if _SEQ_LINE_RE.match(cleaned):
            break
        kv = _split_kv(cleaned)
        if kv is None:
            idx += 1
            continue
        key, val_str = kv
        key_path = f"{prefix}.{key}".lstrip(".")
        line_map[key_path] = idx + 1
        result[key], idx = _parse_value(lines, idx, cur_indent, val_str, line_map, key_path)
    return result, idx


def _parse_seq_scalar(lines: list[str], idx: int, indent: int, item_str: str) -> tuple[object, int]:
    if item_str in _BLOCK_INDICATORS:
        return _collect_block_scalar(lines, idx + 1, indent, item_str)
    if item_str.startswith("[") and item_str.endswith("]"):
        return _parse_flow_seq(item_str), idx + 1
    return _unquote_scalar(item_str), idx + 1


def _parse_seq_item(
    lines: list[str], idx: int, indent: int, line_map: dict[str, int], item_path: str
) -> tuple[object, int]:
    after_dash = _strip_comment(lines[idx]).strip()[1:].strip()
    if not after_dash:
        child_idx = _next_content_idx(lines, idx + 1)
        if _has_nested_child(lines, child_idx, indent):
            child_indent = len(lines[child_idx]) - len(lines[child_idx].lstrip(" "))
            return _parse_node(lines, child_idx, child_indent, line_map, item_path)
        return None, idx + 1
    kv = _split_kv(after_dash)
    if kv is None:
        return _parse_seq_scalar(lines, idx, indent, after_dash)
    key, val_str = kv
    key_path = f"{item_path}.{key}"
    line_map[key_path] = idx + 1
    val, next_idx = _parse_value(lines, idx, indent + 2, val_str, line_map, key_path)
    item_dict: dict[str, object] = {key: val}
    if (next_idx := _next_content_idx(lines, next_idx)) < len(lines):
        rest, next_idx = _parse_mapping(lines, next_idx, indent + 1, line_map, item_path)
        item_dict.update(rest)
    return item_dict, next_idx


def _parse_sequence(
    lines: list[str], start_idx: int, indent: int, line_map: dict[str, int], prefix: str
) -> tuple[list, int]:
    items: list[object] = []
    idx = start_idx
    while (idx := _next_content_idx(lines, idx)) < len(lines):
        raw = lines[idx]
        stripped = raw.lstrip(" ")
        cur_indent = len(raw) - len(stripped)
        if cur_indent != indent or not _SEQ_LINE_RE.match(stripped):
            break
        item_path = f"{prefix}[{len(items)}]"
        line_map[item_path] = idx + 1
        item, idx = _parse_seq_item(lines, idx, cur_indent, line_map, item_path)
        items.append(item)
    return items, idx


def _parse_node(
    lines: list[str], idx: int, indent: int, line_map: dict[str, int], prefix: str
) -> tuple[object, int]:
    idx = _next_content_idx(lines, idx)
    if idx >= len(lines):
        return {}, idx
    if _SEQ_LINE_RE.match(lines[idx].lstrip(" ")):
        return _parse_sequence(lines, idx, indent, line_map, prefix)
    return _parse_mapping(lines, idx, indent, line_map, prefix)


def parse_yaml_subset(content: str, file_path: str, scope_id: str = "yaml") -> dict:
    spots = detect_unsupported_yaml(content, file_path, scope_id=scope_id)
    if spots:
        return {"data": {}, "line_map": {}, "blind_spots": spots}
    lines = content.splitlines()
    line_map: dict[str, int] = {}
    start_idx = _next_content_idx(lines, 0)
    if start_idx >= len(lines):
        return {"data": {}, "line_map": {}, "blind_spots": []}
    indent = len(lines[start_idx]) - len(lines[start_idx].lstrip(" "))
    data, _ = _parse_node(lines, start_idx, indent, line_map, "")
    return {"data": data, "line_map": line_map, "blind_spots": []}
