from __future__ import annotations

import re

from zhiyienv.core import schema_core

_INTERP_RE = re.compile(r"\$\{\{.*?\}\}|\$\{[^}]*\}")
_MERGE_RE = re.compile(r"(?:^|\s)<<\s*:")
_ANCHOR_RE = re.compile(r"(?:^|\s)&([A-Za-z0-9_-]+)")
_ALIAS_RE = re.compile(r"(?:^|\s)\*([A-Za-z0-9_-]+)")
_BLOCK_SCALAR_RE = re.compile(r"(?::\s*([|>][+-]?)\s*$|^\s*-\s+([|>][+-]?)\s*$)")
_FLAT_FLOW_SEQ_RE = re.compile(r"^\s*(?:[^\[\]{}]*:\s*|-\s*)\[[^\[\]{}]*\]\s*$")
_IGNORABLE_LINE_RE = re.compile(r"^\s*(?:#|$)")


def _validate_inputs(content: str, file_path: str, contract_kind: str, boundary: str) -> None:
    if not isinstance(content, str):
        raise ValueError("content must be a str")
    for val, name in ((file_path, "file_path"), (contract_kind, "contract_kind"), (boundary, "boundary")):
        if not isinstance(val, str) or not val:
            raise ValueError(f"{name} must be a non-empty str")


def _is_comment_start(text: str, idx: int) -> bool:
    return text[idx] == "#" and (idx == 0 or text[idx - 1].isspace())


def _is_kv_colon(text: str, idx: int) -> bool:
    return text[idx] == ":" and (idx + 1 == len(text) or text[idx + 1].isspace())


def _is_seq_token(text: str) -> bool:
    return text == "-" or text.startswith("- ")


def _has_child_block(tokens: list[tuple[int, int, str, str, str | None]], next_idx: int, base_indent: int) -> bool:
    return next_idx < len(tokens) and tokens[next_idx][1] > base_indent


def _strip_quotes_and_comment(line: str) -> str:
    out: list[str] = []
    quote: str | None = None
    for i, ch in enumerate(line):
        if quote is not None:
            if ch == quote:
                quote = None
            out.append(" ")
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(" ")
            continue
        if _is_comment_start(line, i):
            break
        out.append(ch)
    return "".join(out)


def _strip_inline_comment(text: str) -> str:
    quote: str | None = None
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if _is_comment_start(text, i):
            return text[:i].rstrip()
    return text.rstrip()


def _unquote_scalar(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _check_flow_construct(line_no: int, no_interp: str) -> str | None:
    if ("[" in no_interp or "]" in no_interp) and not _FLAT_FLOW_SEQ_RE.match(no_interp):
        return f"unsupported YAML flow sequence '[...]' at line {line_no}"
    if "{" in no_interp or "}" in no_interp:
        return f"unsupported YAML flow mapping '{{...}}' at line {line_no}"
    return None


def _check_line_construct(line_no: int, unquoted: str) -> str | None:
    if _MERGE_RE.search(unquoted):
        return f"unsupported YAML merge key '<<:' at line {line_no}"
    if m := _ANCHOR_RE.search(unquoted):
        return f"unsupported YAML anchor '&{m.group(1)}' at line {line_no}"
    if m := _ALIAS_RE.search(unquoted):
        return f"unsupported YAML alias '*{m.group(1)}' at line {line_no}"
    return _check_flow_construct(line_no, _INTERP_RE.sub("", unquoted))


def _check_block_scalar(lines: list[str], idx: int, unquoted: str) -> tuple[str | None, int]:
    if not _BLOCK_SCALAR_RE.search(unquoted):
        return None, idx
    header_indent = len(lines[idx]) - len(lines[idx].lstrip(" "))
    detail: str | None = None
    last_body_idx = idx
    for j in range(idx + 1, len(lines)):
        if not lines[j].strip():
            last_body_idx = j
            continue
        if len(lines[j]) - len(lines[j].lstrip(" ")) <= header_indent:
            break
        last_body_idx = j
        if "export " in lines[j]:
            detail = f"unsupported block scalar script construct at line {idx + 1}"
    return detail, last_body_idx


def _detect_line_detail(lines: list[str], idx: int, unquoted: str) -> tuple[str | None, int]:
    detail, last_idx = _check_block_scalar(lines, idx, unquoted)
    if detail is not None:
        return detail, last_idx
    return _check_line_construct(idx + 1, unquoted), last_idx


def _make_yaml_blind_spot(
    file_path: str, contract_kind: str, boundary: str, line_no: int, raw_line: str, detail: str
) -> dict:
    return schema_core.make_blind_spot(
        contract_kind=contract_kind, rule_id="yaml_unsupported_construct", file_path=file_path,
        enclosing_qualname="<module>", line=line_no, norm_snippet=schema_core.normalize_snippet(raw_line),
        boundary=boundary, detail=detail,
    )


def detect_unsupported_yaml(content: str, file_path: str, contract_kind: str = "env_var", boundary: str = "app_runtime") -> list[dict]:
    _validate_inputs(content, file_path, contract_kind, boundary)
    lines = content.removeprefix("\ufeff").splitlines()
    blind_spots: list[dict] = []
    seen_content, idx = False, 0
    while idx < len(lines):
        raw = lines[idx]
        if _IGNORABLE_LINE_RE.match(raw):
            idx += 1
            continue
        unquoted = _strip_quotes_and_comment(raw)
        if unquoted.strip() == "---":
            if seen_content:
                blind_spots.append(_make_yaml_blind_spot(file_path, contract_kind, boundary, idx + 1, raw, f"unsupported YAML multi-document separator '---' at line {idx + 1}"))
            seen_content, idx = True, idx + 1
            continue
        seen_content = True
        detail, last_idx = _detect_line_detail(lines, idx, unquoted)
        if detail is not None:
            blind_spots.append(_make_yaml_blind_spot(file_path, contract_kind, boundary, idx + 1, raw, detail))
        idx = last_idx + 1
    return blind_spots


def _trim_block_tail(body: list[str], indicator: str) -> None:
    if indicator.endswith("+"):
        return
    while body:
        if body[-1].strip():
            break
        body.pop()


def _block_pad(body: list[str]) -> int:
    pad = -1
    for ln in body:
        if ln.strip():
            ind = len(ln) - len(ln.lstrip(" "))
            pad = ind if pad < 0 else min(pad, ind)
    return max(pad, 0)


def _format_block_lines(body: list[str], indicator: str) -> str:
    _trim_block_tail(body, indicator)
    pad = _block_pad(body)
    sep = " " if indicator.startswith(">") else "\n"
    text = sep.join(map(lambda ln: ln[pad:], body))
    if not text or indicator.endswith("-"):
        return text
    return f"{text}\n"


def _consume_block_scalar(lines: list[str], idx: int, header_indent: int) -> tuple[str | None, int]:
    unquoted = _strip_quotes_and_comment(lines[idx])
    m = _BLOCK_SCALAR_RE.search(unquoted)
    if not m:
        return None, idx + 1
    indicator = m.group(1) or m.group(2)
    body: list[str] = []
    j = idx + 1
    while j < len(lines):
        if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip(" ")) <= header_indent:
            break
        body.append(lines[j])
        j += 1
    return _format_block_lines(body, indicator), j


def _tokenize_lines(content: str) -> list[tuple[int, int, str, str, str | None]]:
    lines = content.removeprefix("\ufeff").splitlines()
    tokens: list[tuple[int, int, str, str, str | None]] = []
    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        stripped = raw.lstrip(" ")
        if not stripped or stripped.startswith("#") or _strip_quotes_and_comment(raw).strip() == "---":
            idx += 1
            continue
        indent = len(raw) - len(stripped)
        block_val, next_idx = _consume_block_scalar(lines, idx, indent)
        tokens.append((idx + 1, indent, stripped, raw, block_val))
        idx = next_idx
    return tokens


def _split_key_value(text: str) -> tuple[str, str] | None:
    quote: str | None = None
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if _is_kv_colon(text, i):
            return _unquote_scalar(text[:i].strip()), text[i + 1 :].strip()
    return None


def _toggle_quote(ch: str, quote: str | None) -> str | None:
    if ch not in ("'", '"'):
        return quote
    if quote is None:
        return ch
    return None if quote == ch else quote


def _parse_flow_sequence(text: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in text[1:-1].strip() + ",":
        quote = _toggle_quote(ch, quote)
        if ch == "," and quote is None:
            val = "".join(buf).strip()
            buf.clear()
            if val:
                items.append(_unquote_scalar(val))
            continue
        buf.append(ch)
    return items


def _parse_scalar_value(val_clean: str, block_val: str | None = None) -> object:
    if block_val is not None:
        return block_val
    if val_clean == "":
        return None
    if val_clean.startswith("[") and val_clean.endswith("]"):
        return _parse_flow_sequence(val_clean)
    return _unquote_scalar(val_clean)


def _record_indent_error(ctx: dict, line_no: int, raw_line: str) -> None:
    spot = _make_yaml_blind_spot(ctx["file_path"], ctx["contract_kind"], ctx["boundary"], line_no, raw_line, f"invalid YAML indentation at line {line_no}")
    ctx["blind_spots"].append(spot)


def _parse_sequence_item(tokens: list[tuple[int, int, str, str, str | None]], idx: int, base_indent: int, prefix: str, item_idx: int, ctx: dict) -> tuple[object, int]:
    line_no, _, text, _, block_val = tokens[idx]
    item_path = f"{prefix}.{item_idx}".lstrip(".")
    ctx["line_map"][item_path] = line_no
    after_dash = text[1:].lstrip(" ")
    kv = _split_key_value(after_dash)
    if kv is None:
        return _parse_scalar_value(_strip_inline_comment(after_dash), block_val), idx + 1
    key, raw_val = kv
    ctx["line_map"][f"{item_path}.{key}"] = line_no
    val_clean = _strip_inline_comment(raw_val)
    item_dict: dict[str, object] = {key: _parse_scalar_value(val_clean, block_val)}
    next_idx = idx + 1
    if not val_clean and _has_child_block(tokens, next_idx, base_indent):
        item_dict[key], next_idx = _parse_block(tokens, next_idx, tokens[next_idx][1], f"{item_path}.{key}", ctx)
    if _has_child_block(tokens, next_idx, base_indent):
        extra, next_idx = _parse_block(tokens, next_idx, tokens[next_idx][1], item_path, ctx)
        if isinstance(extra, dict):
            item_dict.update(extra)
    return item_dict, next_idx


def _parse_mapping_entry(tokens: list[tuple[int, int, str, str, str | None]], idx: int, base_indent: int, prefix: str, ctx: dict) -> tuple[str, object, int]:
    line_no, _, text, raw, block_val = tokens[idx]
    kv = _split_key_value(text)
    if kv is None:
        _record_indent_error(ctx, line_no, raw)
        return "", None, idx + 1
    key, raw_val = kv
    path = f"{prefix}.{key}".lstrip(".")
    ctx["line_map"][path] = line_no
    if block_val is not None:
        return key, block_val, idx + 1
    val_clean = _strip_inline_comment(raw_val)
    if val_clean == "" and _has_child_block(tokens, idx + 1, base_indent):
        child, next_idx = _parse_block(tokens, idx + 1, tokens[idx + 1][1], path, ctx)
        return key, child, next_idx
    return key, _parse_scalar_value(val_clean), idx + 1


def _step_block(tokens: list[tuple[int, int, str, str, str | None]], idx: int, base_indent: int, prefix: str, is_seq: bool, seq_out: list[object], map_out: dict[str, object], ctx: dict) -> int:
    if is_seq:
        item, next_idx = _parse_sequence_item(tokens, idx, base_indent, prefix, len(seq_out), ctx)
        seq_out.append(item)
        return next_idx
    key, val, next_idx = _parse_mapping_entry(tokens, idx, base_indent, prefix, ctx)
    if key:
        map_out[key] = val
    return next_idx


def _parse_block(tokens: list[tuple[int, int, str, str, str | None]], idx: int, base_indent: int, prefix: str, ctx: dict) -> tuple[object, int]:
    is_seq = _is_seq_token(tokens[idx][2])
    seq_out: list[object] = []
    map_out: dict[str, object] = {}
    while idx < len(tokens) and tokens[idx][1] >= base_indent:
        if tokens[idx][1] > base_indent:
            _record_indent_error(ctx, tokens[idx][0], tokens[idx][3])
            idx += 1
            continue
        if _is_seq_token(tokens[idx][2]) != is_seq:
            break
        idx = _step_block(tokens, idx, base_indent, prefix, is_seq, seq_out, map_out, ctx)
    return (map_out, seq_out)[is_seq], idx


def parse_yaml_subset(content: str, file_path: str, contract_kind: str = "env_var", boundary: str = "app_runtime") -> dict:
    _validate_inputs(content, file_path, contract_kind, boundary)
    blind_spots = detect_unsupported_yaml(content, file_path, contract_kind, boundary)
    tokens = _tokenize_lines(content)
    if not tokens:
        return {"data": {}, "line_map": {}, "blind_spots": blind_spots}
    ctx = {"file_path": file_path, "contract_kind": contract_kind, "boundary": boundary, "line_map": {}, "blind_spots": blind_spots}
    data, _ = _parse_block(tokens, 0, tokens[0][1], "", ctx)
    return {"data": data, "line_map": ctx["line_map"], "blind_spots": ctx["blind_spots"]}
