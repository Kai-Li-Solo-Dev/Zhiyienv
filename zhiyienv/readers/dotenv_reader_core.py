from __future__ import annotations

import re
from typing import Any

from zhiyienv.core.schema_core import make_consumer, make_provider, normalize_snippet

_TEMPLATE_SUFFIXES = (".example", ".sample", ".template")
_TEMPLATE_SEGMENTS = frozenset({"example", "sample", "template"})
_DEV_OVERRIDE_SEGMENTS = frozenset({"local", "dev", "development", "test", "testing"})
_ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_SUB_RE = re.compile(r"(?<!\\)\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:-|-)([^}]*))?\}")
_DOUBLE_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}


def _classify_dotenv_role(file_path: str) -> str:
    name = file_path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
    idx = name.find(".env")
    segments = set(filter(None, name[idx + 4 :].split("."))) if idx != -1 else set()
    if name.endswith(_TEMPLATE_SUFFIXES) or (segments & _TEMPLATE_SEGMENTS):
        return "template"
    if segments & _DEV_OVERRIDE_SEGMENTS:
        return "dev_override"
    return "default"


def _scan_double_quoted(raw: str) -> str:
    out: list[str] = []
    i = 1
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\":
            if i + 1 < n:
                nxt = raw[i + 1]
                out.append(_DOUBLE_ESCAPES.get(nxt, "\\" + nxt))
                i += 2
                continue
        elif ch == '"':
            break
        out.append(ch)
        i += 1
    return "".join(out)


def _scan_single_quoted(raw: str) -> str:
    end = raw.find("'", 1)
    if end == -1:
        return raw[1:]
    return raw[1:end]


def _parse_value(raw: str) -> tuple[str | None, str]:
    stripped = raw.strip()
    if not stripped:
        return None, "unquoted"
    if stripped[0] == '"':
        val, style = _scan_double_quoted(stripped), "double"
    elif stripped[0] == "'":
        val, style = _scan_single_quoted(stripped), "single"
    elif stripped.startswith("#"):
        return None, "unquoted"
    else:
        val, style = re.split(r"\s+#", stripped, maxsplit=1)[0].strip(), "unquoted"
    if val == "":
        return None, style
    return val, style


def _parse_assignment_line(line: str) -> tuple[str, str | None, str] | None:
    if not line or line.lstrip().startswith("#"):
        return None
    match = _ASSIGN_RE.match(line)
    if match is None:
        return None
    value, quote_style = _parse_value(match.group(2))
    return match.group(1), value, quote_style


def _extract_substitutions(value: str) -> list[tuple[str, bool, str | None]]:
    subs: list[tuple[str, bool, str | None]] = []
    for match in _SUB_RE.finditer(value):
        ref_key = match.group(1)
        op = match.group(2)
        sub_default = match.group(3)
        had_default = op in {":-", "-"}
        resolved_default = sub_default if (had_default and sub_default not in (None, "")) else None
        subs.append((ref_key, had_default, resolved_default))
    return subs


def _build_provider(
    key: str, value: str | None, quote_style: str, role: str,
    file_path: str, line_no: int, norm_snippet: str,
    ordinals: dict[tuple[str, str], int],
) -> dict[str, Any]:
    ord_key = ("dotenv_assignment", key)
    ordinal = ordinals.get(ord_key, 0)
    ordinals[ord_key] = ordinal + 1
    return make_provider(
        key=key,
        kind="dotenv_assignment",
        file_path=file_path,
        line=line_no,
        norm_snippet=norm_snippet,
        scope_id=f"dotenv:{file_path}",
        enclosing_qualname="<dotenv>",
        origin="static",
        ordinal=ordinal,
        default=value,
        metadata={"dotenv_role": role, "quote_style": quote_style},
    )


def _build_consumers_for_line(
    key: str, value: str | None, quote_style: str, role: str,
    file_path: str, line_no: int, norm_snippet: str,
    ordinals: dict[tuple[str, str], int],
) -> list[dict[str, Any]]:
    if quote_style == "single" or not value:
        return []
    consumers: list[dict[str, Any]] = []
    for ref_key, had_default, sub_default in _extract_substitutions(value):
        ord_key = ("dotenv_substitution", ref_key)
        ordinal = ordinals.get(ord_key, 0)
        ordinals[ord_key] = ordinal + 1
        consumers.append(make_consumer(
            key=ref_key, kind="dotenv_substitution", file_path=file_path,
            line=line_no, norm_snippet=norm_snippet,
            scope_id=f"dotenv:{file_path}", enclosing_qualname="<dotenv>",
            origin="static", ordinal=ordinal,
            had_default=had_default, default=sub_default,
            metadata={"dotenv_role": role, "target_key": key},
        ))
    return consumers


def extract_dotenv(file_path: str, content: str) -> dict[str, list[dict[str, Any]]]:
    role = _classify_dotenv_role(file_path)
    ordinals: dict[tuple[str, str], int] = {}
    consumers: list[dict[str, Any]] = []
    providers: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        parsed = _parse_assignment_line(raw_line)
        if parsed is None:
            continue
        key, value, quote_style = parsed
        norm_snippet = normalize_snippet(raw_line)
        providers.append(_build_provider(
            key, value, quote_style, role, file_path, line_no, norm_snippet, ordinals
        ))
        consumers.extend(_build_consumers_for_line(
            key, value, quote_style, role, file_path, line_no, norm_snippet, ordinals
        ))
    return {"consumers": consumers, "providers": providers, "launch_edges": [], "blind_spots": []}
