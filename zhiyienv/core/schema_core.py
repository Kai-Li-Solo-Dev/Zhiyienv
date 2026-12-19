"""Core schema constants, hashing, normalization, and record builders."""

from __future__ import annotations

import hashlib
import json
from typing import Any

SCHEMA_VERSION = "1.0.0"
ENVELOPE_SOURCE = "zhiyienv"
MAX_WALKED_ENTRIES = 10_000
MAX_FILE_BYTES = 2 * 1024 * 1024

FACT_ENVELOPE_STATUSES = frozenset({"open", "confirmed", "rejected", "needs-info"})
TARGET_KINDS = frozenset({"repo_target", "external_binary", "dynamic_target"})

EXIT_OK = 0
EXIT_GATE_BLOCK = 1
EXIT_USAGE_ERROR = 2
EXIT_SYSTEM_ERROR = 3


def _require_non_empty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _require_all_non_empty(pairs: tuple[tuple[str, Any], ...]) -> None:
    for name, value in pairs:
        _require_non_empty_str(value, name)


def _require_int_min(value: Any, minimum: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an int >= {minimum}")
    return value


def _require_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool")
    return value


def _require_status(value: Any, allowed: frozenset[str], name: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{name} must be one of {sorted(allowed)}")
    return value


def _require_dict_or_none(value: Any, name: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a dict or None")
    return dict(value)


def _require_str_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
        raise ValueError(f"{name} must be a list of strings")
    return list(value)


def _validate_fact_inputs(
    key: str, scope_id: str, kind: str, file_path: str, enclosing_qualname: str,
    line: int, origin: str, ordinal: int, metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    _require_all_non_empty((
        ("key", key), ("scope_id", scope_id), ("kind", kind),
        ("file_path", file_path), ("enclosing_qualname", enclosing_qualname), ("origin", origin),
    ))
    _require_int_min(line, 1, "line")
    _require_int_min(ordinal, 0, "ordinal")
    return _require_dict_or_none(metadata, "metadata")


def normalize_snippet(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    return " ".join(text.split())


def compute_fact_id(
    fact_type: str, file_path: str, enclosing_qualname: str, kind: str, key: str, ordinal: int = 0
) -> str:
    _require_all_non_empty((
        ("fact_type", fact_type), ("file_path", file_path),
        ("enclosing_qualname", enclosing_qualname), ("kind", kind), ("key", key),
    ))
    _require_int_min(ordinal, 0, "ordinal")
    payload = f"{fact_type}|{file_path}|{enclosing_qualname}|{kind}|{key}"
    if ordinal > 0:
        payload = f"{payload}#{ordinal}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def compute_expr_hash(norm_snippet: str) -> str:
    if not isinstance(norm_snippet, str):
        raise ValueError("norm_snippet must be a str")
    return hashlib.sha1(norm_snippet.encode("utf-8")).hexdigest()[:12]


def compute_decision_fp(
    fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str
) -> str:
    _require_all_non_empty((
        ("fact_id", fact_id), ("expr_hash", expr_hash), ("status", status),
        ("reason", reason), ("approver", approver), ("created_at", created_at),
    ))
    payload = {
        "fact_id": fact_id, "expr_hash": expr_hash, "status": status,
        "reason": reason, "approver": approver, "created_at": created_at,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def make_consumer(
    key: str, scope_id: str, kind: str, file_path: str, enclosing_qualname: str,
    line: int, norm_snippet: str, had_default: bool = False, default: Any = None,
    origin: str = "static", ordinal: int = 0, metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = _validate_fact_inputs(
        key, scope_id, kind, file_path, enclosing_qualname, line, origin, ordinal, metadata
    )
    _require_bool(had_default, "had_default")
    return {
        "fact_type": "consumer",
        "fact_id": compute_fact_id("consumer", file_path, enclosing_qualname, kind, key, ordinal),
        "expr_hash": compute_expr_hash(norm_snippet),
        "key": key, "scope_id": scope_id, "kind": kind, "file_path": file_path,
        "enclosing_qualname": enclosing_qualname, "line": line, "norm_snippet": norm_snippet,
        "had_default": had_default, "default": default, "origin": origin,
        "ordinal": ordinal, "metadata": meta,
    }


def make_provider(
    key: str, scope_id: str, kind: str, file_path: str, enclosing_qualname: str,
    line: int, norm_snippet: str, default: Any = None, origin: str = "static",
    ordinal: int = 0, metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = _validate_fact_inputs(
        key, scope_id, kind, file_path, enclosing_qualname, line, origin, ordinal, metadata
    )
    return {
        "fact_type": "provider",
        "fact_id": compute_fact_id("provider", file_path, enclosing_qualname, kind, key, ordinal),
        "expr_hash": compute_expr_hash(norm_snippet),
        "key": key, "scope_id": scope_id, "kind": kind, "file_path": file_path,
        "enclosing_qualname": enclosing_qualname, "line": line, "norm_snippet": norm_snippet,
        "default": default, "origin": origin, "ordinal": ordinal, "metadata": meta,
    }


def make_launch_edge(
    source_scope: str, target_kind: str, target_ref: str, file_path: str,
    enclosing_qualname: str, line: int, norm_snippet: str,
    inherits_env: bool = True, ordinal: int = 0,
) -> dict[str, Any]:
    _require_all_non_empty((
        ("source_scope", source_scope), ("target_ref", target_ref),
        ("file_path", file_path), ("enclosing_qualname", enclosing_qualname),
    ))
    _require_status(target_kind, TARGET_KINDS, "target_kind")
    _require_int_min(line, 1, "line")
    _require_int_min(ordinal, 0, "ordinal")
    _require_bool(inherits_env, "inherits_env")
    fid = compute_fact_id("launch_edge", file_path, enclosing_qualname, target_kind, target_ref, ordinal)
    return {
        "fact_type": "launch_edge", "fact_id": fid, "expr_hash": compute_expr_hash(norm_snippet),
        "source_scope": source_scope, "target_kind": target_kind, "target_ref": target_ref,
        "file_path": file_path, "enclosing_qualname": enclosing_qualname, "line": line,
        "norm_snippet": norm_snippet, "inherits_env": inherits_env, "ordinal": ordinal,
    }


def make_blind_spot(
    rule_id: str, scope_id: str, file_path: str, enclosing_qualname: str,
    line: int, norm_snippet: str, detail: str, ordinal: int = 0,
    runtime_evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require_all_non_empty((
        ("rule_id", rule_id), ("scope_id", scope_id), ("file_path", file_path),
        ("enclosing_qualname", enclosing_qualname), ("detail", detail),
    ))
    _require_int_min(line, 1, "line")
    _require_int_min(ordinal, 0, "ordinal")
    if runtime_evidence is not None and not isinstance(runtime_evidence, list):
        raise ValueError("runtime_evidence must be a list or None")
    ev = [] if runtime_evidence is None else list(runtime_evidence)
    fid = compute_fact_id("blind_spot", file_path, enclosing_qualname, rule_id, scope_id, ordinal)
    return {
        "fact_type": "blind_spot", "fact_id": fid, "expr_hash": compute_expr_hash(norm_snippet),
        "rule_id": rule_id, "scope_id": scope_id, "file_path": file_path,
        "enclosing_qualname": enclosing_qualname, "line": line, "norm_snippet": norm_snippet,
        "detail": detail, "ordinal": ordinal, "runtime_evidence": ev,
    }


def make_decision(
    fact_id: str, expr_hash: str, status: str, reason: str,
    approver: str, created_at: str, decision_fp: str | None = None,
) -> dict[str, Any]:
    _require_all_non_empty((
        ("fact_id", fact_id), ("expr_hash", expr_hash), ("status", status),
        ("reason", reason), ("approver", approver), ("created_at", created_at),
    ))
    fp = (
        compute_decision_fp(fact_id, expr_hash, status, reason, approver, created_at)
        if decision_fp is None
        else _require_non_empty_str(decision_fp, "decision_fp")
    )
    return {
        "fact_id": fact_id, "expr_hash": expr_hash, "status": status,
        "reason": reason, "approver": approver, "created_at": created_at, "decision_fp": fp,
    }


def make_verdict(
    fact_id: str, key: str, scope_id: str, verdict_kind: str, blocking: bool,
    rule_id: str, summary: str, evidence: list[str], confirmed_by: str,
    envelope_status: str, decision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _require_all_non_empty((
        ("fact_id", fact_id), ("key", key), ("scope_id", scope_id),
        ("verdict_kind", verdict_kind), ("rule_id", rule_id),
        ("summary", summary), ("confirmed_by", confirmed_by),
    ))
    _require_bool(blocking, "blocking")
    ev = _require_str_list(evidence, "evidence")
    _require_status(envelope_status, FACT_ENVELOPE_STATUSES, "envelope_status")
    dec = None if decision is None else _require_dict_or_none(decision, "decision")
    return {
        "fact_id": fact_id, "key": key, "scope_id": scope_id,
        "verdict_kind": verdict_kind, "blocking": blocking, "rule_id": rule_id,
        "summary": summary, "evidence": ev, "confirmed_by": confirmed_by,
        "envelope_status": envelope_status, "decision": dec,
    }
