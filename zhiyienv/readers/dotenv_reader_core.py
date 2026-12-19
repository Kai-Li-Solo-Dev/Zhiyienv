from __future__ import annotations

import re

from zhiyienv.core import schema_core

_ACTIVE_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_COMMENTED_LINE_RE = re.compile(r"^\s*#\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_SECTION_RE = re.compile(r"^#\s*\[([^\[\]\n]*)\]\s*$")
_SUBST_RE = re.compile(r"(?<!\\)\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:-|-)([^}]*)|:\?[^}]*)?\}")
_INLINE_COMMENT_RE = re.compile(r"\s+#.*$")
_DOUBLE_ESCAPES: dict[str, str] = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t"}
_SINGLE_ESCAPES: dict[str, str] = {"\\": "\\", "'": "'"}


def _require_str_arg(value: object, name: str, non_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a str")
    if non_empty and not value.strip():
        raise ValueError(f"{name} must be a non-empty str")
    return value


def _find_closing_quote(text: str, quote_char: str) -> int:
    escaped = False
    for idx in range(1, len(text)):
        ch = text[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == quote_char:
            return idx
    return -1


def _is_valid_trailing(trailing: str) -> bool:
    stripped = trailing.strip()
    return not stripped or stripped.startswith("#")


def _unescape_quoted(inner: str, quote_char: str) -> str:
    escapes = _DOUBLE_ESCAPES if quote_char == '"' else _SINGLE_ESCAPES
    out: list[str] = []
    i = 0
    while i < len(inner):
        if inner[i] == "\\":
            if i + 1 < len(inner):
                nxt = inner[i + 1]
                out.append(escapes.get(nxt, "\\" + nxt))
                i += 2
                continue
        out.append(inner[i])
        i += 1
    return "".join(out)


def _strip_inline_comment(text: str) -> str:
    if text.startswith("#"):
        return ""
    return _INLINE_COMMENT_RE.sub("", text).strip()


def _parse_section_header(stripped: str) -> str | None:
    match = _SECTION_RE.match(stripped)
    if not match:
        return None
    name = match.group(1).strip()
    return f"dotenv:{name}" if name else "dotenv:root"


def _parse_env_line(raw_line: str) -> tuple[str, str, bool] | None:
    if match := _ACTIVE_LINE_RE.match(raw_line):
        return match.group(1), match.group(2), False
    if match := _COMMENTED_LINE_RE.match(raw_line):
        return match.group(1), match.group(2), True
    return None


def _build_provider_fact(
    file_path: str, boundary: str, qualname: str, line_no: int,
    raw_line: str, parsed: tuple[str, str, bool], seen: dict[tuple[str, str, str], int],
) -> dict:
    key, raw_val, commented = parsed
    kind = "dotenv_commented_declare" if commented else "dotenv_declare"
    counter_key = (qualname, kind, key)
    ordinal = seen.get(counter_key, 0)
    seen[counter_key] = ordinal + 1
    parsed_val = split_dotenv_value(raw_val)
    return schema_core.make_boundary_fact(
        domain_type="boundary_providers", contract_kind="env_var", key=key,
        boundary=boundary, kind=kind, file_path=file_path,
        enclosing_qualname=qualname, line=line_no,
        norm_snippet=schema_core.normalize_snippet(raw_line),
        origin="static", ordinal=ordinal,
        metadata={"default": parsed_val, "commented": commented},
    )


def split_dotenv_value(raw_value: str) -> str:
    stripped = _require_str_arg(raw_value, "raw_value").strip()
    if len(stripped) >= 2 and stripped[0] in ('"', "'"):
        quote_char = stripped[0]
        end_idx = _find_closing_quote(stripped, quote_char)
        if end_idx != -1 and _is_valid_trailing(stripped[end_idx + 1 :]):
            return _unescape_quoted(stripped[1:end_idx], quote_char)
    return _strip_inline_comment(stripped)


def extract_substitutions(value: str) -> list[dict]:
    _require_str_arg(value, "value")
    results: list[dict] = []
    for match in _SUBST_RE.finditer(value):
        has_default = match.group(2) is not None
        results.append({
            "key": match.group(1),
            "has_default": has_default,
            "default": match.group(3) if has_default else None,
        })
    return results


def extract_dotenv(file_path: str, content: str, boundary: str = "app_runtime") -> dict:
    _require_str_arg(file_path, "file_path", non_empty=True)
    _require_str_arg(content, "content")
    _require_str_arg(boundary, "boundary", non_empty=True)
    text = content.removeprefix("\ufeff")
    qualname = "dotenv:root"
    providers: list[dict] = []
    seen: dict[tuple[str, str, str], int] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if sec := _parse_section_header(stripped):
            qualname = sec
            continue
        if parsed := _parse_env_line(raw_line):
            providers.append(_build_provider_fact(file_path, boundary, qualname, line_no, raw_line, parsed, seen))
    return {"consumers": [], "providers": providers, "blind_spots": []}
