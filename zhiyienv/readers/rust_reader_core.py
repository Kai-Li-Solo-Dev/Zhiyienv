from __future__ import annotations

import re
from typing import Any

from zhiyienv.core.schema_core import (
    make_blind_spot,
    make_consumer,
    make_launch_edge,
    make_provider,
    normalize_snippet,
)

_COMMENT_OR_STRING_RE = re.compile(
    r'b?r(?P<hashes>#*)"[\s\S]*?"(?P=hashes)'
    r'|b?"(?:\\.|[^"\\])*"'
    r"|//[^\n]*"
    r"|/\*[\s\S]*?\*/"
)

_CONSUMER_PATTERNS: tuple[tuple[re.Pattern[str], str, bool], ...] = (
    (re.compile(r'\benv::var\s*\(\s*"([^"\\\n]+)"\s*\)'), "rust_env_var", False),
    (re.compile(r'\benv::var_os\s*\(\s*"([^"\\\n]+)"\s*\)'), "rust_env_var_os", False),
    (re.compile(r'\boption_env!\s*\(\s*"([^"\\\n]+)"'), "rust_option_env", True),
    (re.compile(r'\benv!\s*\(\s*"([^"\\\n]+)"'), "rust_env_macro", False),
)

_COMMAND_NEW_RE = re.compile(r'\bCommand::new\s*\(\s*"([^"\\\n]+)"\s*\)([^;]*)')
_COMMAND_ENV_RE = re.compile(r'\.env\s*\(\s*"([^"\\\n]+)"\s*,')
_RESIDUAL_ENV_RE = re.compile(r"\benv::(var_os|var|vars_os|vars)\b")


def _strip_comments(source: str) -> str:
    return _COMMENT_OR_STRING_RE.sub(
        lambda m: "\n" * m.group(0).count("\n")
        if m.group(0).startswith(("//", "/*"))
        else m.group(0),
        source,
    )


def _resolve_scope_id(file_path: str) -> str:
    if file_path.endswith("build.rs"):
        return f"cargo_build:{file_path}"
    return f"file:{file_path}"


def _line_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _line_snippet(lines: list[str], line: int) -> str:
    if 1 <= line <= len(lines):
        return normalize_snippet(lines[line - 1])
    return ""


def _next_ordinal(
    ordinals: dict[tuple[str, str, str], int],
    fact_type: str,
    kind: str,
    key: str,
) -> int:
    bucket = (fact_type, kind, key)
    idx = ordinals.get(bucket, 0)
    ordinals[bucket] = idx + 1
    return idx


def _extract_consumers(
    cleaned: str,
    lines: list[str],
    file_path: str,
    scope_id: str,
    ordinals: dict[tuple[str, str, str], int],
) -> tuple[list[dict[str, Any]], set[int]]:
    consumers: list[dict[str, Any]] = []
    proven_offsets: set[int] = set()
    for pattern, kind, had_default in _CONSUMER_PATTERNS:
        for match in pattern.finditer(cleaned):
            key = match.group(1)
            line = _line_at(cleaned, match.start())
            proven_offsets.add(match.start())
            consumers.append(make_consumer(
                key=key, file_path=file_path, line=line,
                ordinal=_next_ordinal(ordinals, "consumer", kind, key),
                scope_id=scope_id, kind=kind,
                enclosing_qualname="<module>", had_default=had_default,
                norm_snippet=_line_snippet(lines, line),
            ))
    return consumers, proven_offsets


def _extract_command_launches(
    cleaned: str, file_path: str, ordinals: dict[tuple[str, str, str], int],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    providers: list[dict[str, Any]] = []
    launch_edges: list[dict[str, Any]] = []
    for match in _COMMAND_NEW_RE.finditer(cleaned):
        env_matches = list(_COMMAND_ENV_RE.finditer(match.group(2)))
        if not env_matches:
            continue
        cmd, line = match.group(1), _line_at(cleaned, match.start())
        call_scope, snippet = f"call:{file_path}:{line}", normalize_snippet(match.group(0))
        launch_edges.append(make_launch_edge(
            source_scope=call_scope, target_kind="external_binary", target_ref=cmd,
            file_path=file_path, line=line, enclosing_qualname="<module>",
            ordinal=_next_ordinal(ordinals, "launch_edge", "external_binary", cmd),
            inherits_env=True, norm_snippet=snippet))
        for env_m in env_matches:
            key, env_line = env_m.group(1), _line_at(cleaned, match.start(2) + env_m.start())
            providers.append(make_provider(
                key=key, file_path=file_path, line=env_line, scope_id=call_scope,
                ordinal=_next_ordinal(ordinals, "provider", "rust_command_env", key),
                kind="rust_command_env", enclosing_qualname="<module>", norm_snippet=snippet))
    return providers, launch_edges


def _extract_residual_taint(
    cleaned: str,
    lines: list[str],
    file_path: str,
    scope_id: str,
    proven_offsets: set[int],
    ordinals: dict[tuple[str, str, str], int],
) -> list[dict[str, Any]]:
    blind_spots: list[dict[str, Any]] = []
    for match in _RESIDUAL_ENV_RE.finditer(cleaned):
        if match.start() in proven_offsets:
            continue
        fn_name = match.group(1)
        line = _line_at(cleaned, match.start())
        blind_spots.append(make_blind_spot(
            rule_id="residual_env_taint", scope_id=scope_id,
            file_path=file_path, line=line,
            ordinal=_next_ordinal(ordinals, "blind_spot", "residual_env_taint", fn_name),
            enclosing_qualname="<module>",
            detail=f"Unproven env::{fn_name} reference",
            norm_snippet=_line_snippet(lines, line),
        ))
    return blind_spots


def extract_rust_env(file_path: str, content: str) -> dict[str, Any]:
    cleaned = _strip_comments(content)
    lines = content.splitlines()
    scope_id = _resolve_scope_id(file_path)
    ordinals: dict[tuple[str, str, str], int] = {}
    consumers, proven_offsets = _extract_consumers(
        cleaned, lines, file_path, scope_id, ordinals
    )
    providers, launch_edges = _extract_command_launches(
        cleaned, file_path, ordinals
    )
    blind_spots = _extract_residual_taint(
        cleaned, lines, file_path, scope_id, proven_offsets, ordinals
    )
    return {
        "consumers": consumers,
        "providers": providers,
        "launch_edges": launch_edges,
        "blind_spots": blind_spots,
    }
