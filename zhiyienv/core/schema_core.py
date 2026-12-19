from __future__ import annotations

import hashlib
import json
import re

SCHEMA_VERSION: str = "1.0.0"
ENVELOPE_SOURCE: str = "zhiyienv"
MAX_WALKED_ENTRIES: int = 10_000
MAX_FILE_BYTES: int = 2 * 1024 * 1024
MAX_PACK_BYTES: int = 4096
MAX_PACK_LIST_ITEMS: int = 10

DOMAIN_TYPES: tuple[str, ...] = (
    "boundary_consumers",
    "boundary_providers",
    "boundary_blind_spots",
    "boundary_coverage",
)
FACT_ENVELOPE_STATUSES: frozenset[str] = frozenset(
    {"open", "confirmed", "rejected", "needs-info"}
)

EXIT_OK: int = 0
EXIT_GATE_BLOCK: int = 1
EXIT_USAGE_ERROR: int = 2
EXIT_SYSTEM_ERROR: int = 3

_BOUNDARY_FACT_TYPES: frozenset[str] = frozenset(
    {"boundary_consumers", "boundary_providers"}
)
_ENVELOPE_STATUSES: frozenset[str] = frozenset({"ok", "partial", "unavailable"})
_EXIT_STATUSES: frozenset[str] = frozenset(
    {"clean", "gate_block", "usage_or_contract_error", "system_error"}
)
_CONFIRMED_BY_VALUES: frozenset[str] = frozenset({"rule", "unchecked"})


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty str")
    return value


def _require_non_neg_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative int")
    return value


def _require_str_list(value: object, name: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    for idx, item in enumerate(value):
        if not isinstance(item, str):
            raise ValueError(f"{name}[{idx}] must be a str")
    return list(value)


def _require_dict_list(value: object, name: str) -> list[dict]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    for idx, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(f"{name}[{idx}] must be a dict")
    return list(value)


def _require_in_set(
    value: object, valid: frozenset[str] | tuple[str, ...], name: str
) -> str:
    if not isinstance(value, str) or value not in valid:
        raise ValueError(f"{name} must be one of {sorted(valid)}")
    return value


def _copy_optional_dict(value: object, name: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a dict or None")
    return dict(value)


def _validate_finding(finding: object, idx: int) -> dict:
    if not isinstance(finding, dict):
        raise ValueError(f"findings[{idx}] must be a dict")
    _require_non_empty_str(finding.get("logical_id"), f"findings[{idx}].logical_id")
    _require_non_empty_str(finding.get("summary"), f"findings[{idx}].summary")
    if not isinstance(finding.get("evidence"), dict):
        raise ValueError(f"findings[{idx}].evidence must be a dict")
    _require_in_set(finding.get("confirmed_by"), _CONFIRMED_BY_VALUES, f"findings[{idx}].confirmed_by")
    _require_in_set(finding.get("status"), FACT_ENVELOPE_STATUSES, f"findings[{idx}].status")
    return dict(finding)


def _validate_unchecked_scope(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("unchecked_scope must be a list")
    out: list[dict[str, str]] = []
    for idx, entry in enumerate(value):
        if not isinstance(entry, dict):
            raise ValueError(f"unchecked_scope[{idx}] must be a dict")
        item = _require_non_empty_str(entry.get("item"), f"unchecked_scope[{idx}].item")
        reason = _require_non_empty_str(entry.get("reason"), f"unchecked_scope[{idx}].reason")
        out.append({"item": item, "reason": reason})
    return out


def normalize_snippet(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    return re.sub(r"\s+", " ", text).strip()


def compute_fact_id(
    domain_type: str, contract_kind: str, file_path: str,
    enclosing_qualname: str, kind: str, key: str, ordinal: int = 0,
) -> str:
    for val, name in (
        (domain_type, "domain_type"), (contract_kind, "contract_kind"),
        (file_path, "file_path"), (enclosing_qualname, "enclosing_qualname"),
        (kind, "kind"), (key, "key"),
    ):
        _require_non_empty_str(val, name)
    _require_non_neg_int(ordinal, "ordinal")
    raw = f"{domain_type}|{contract_kind}|{file_path}|{enclosing_qualname}|{kind}|{key}"
    base = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return base if ordinal == 0 else f"{base}#{ordinal}"


def compute_expr_hash(norm_snippet: str) -> str:
    if not isinstance(norm_snippet, str):
        raise ValueError("norm_snippet must be a str")
    return hashlib.sha1(norm_snippet.encode("utf-8")).hexdigest()[:12]


def compute_decision_fp(
    fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str
) -> str:
    for val, name in (
        (fact_id, "fact_id"), (expr_hash, "expr_hash"), (status, "status"),
        (reason, "reason"), (approver, "approver"), (created_at, "created_at"),
    ):
        _require_non_empty_str(val, name)
    payload = json.dumps(
        {"fact_id": fact_id, "expr_hash": expr_hash, "status": status,
         "reason": reason, "approver": approver, "created_at": created_at},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def make_boundary_fact(
    domain_type: str, contract_kind: str, key: str, boundary: str, kind: str,
    file_path: str, enclosing_qualname: str, line: int, norm_snippet: str,
    origin: str = "static", ordinal: int = 0, metadata: dict | None = None,
) -> dict:
    _require_in_set(domain_type, _BOUNDARY_FACT_TYPES, "domain_type")
    for val, name in (
        (contract_kind, "contract_kind"), (key, "key"), (boundary, "boundary"),
        (kind, "kind"), (file_path, "file_path"), (enclosing_qualname, "enclosing_qualname"),
        (origin, "origin"),
    ):
        _require_non_empty_str(val, name)
    _require_non_neg_int(line, "line")
    if not isinstance(norm_snippet, str):
        raise ValueError("norm_snippet must be a str")
    meta = _copy_optional_dict(metadata, "metadata")
    fact_id = compute_fact_id(domain_type, contract_kind, file_path, enclosing_qualname, kind, key, ordinal)
    return {
        "fact_id": fact_id, "expr_hash": compute_expr_hash(norm_snippet),
        "type": domain_type, "contract_kind": contract_kind, "key": key,
        "boundary": boundary, "kind": kind, "file": file_path,
        "enclosing_qualname": enclosing_qualname, "line": line,
        "norm_snippet": norm_snippet, "origin": origin, "metadata": meta,
    }


def make_blind_spot(
    contract_kind: str, rule_id: str, file_path: str, enclosing_qualname: str,
    line: int, norm_snippet: str, boundary: str, detail: str,
    ordinal: int = 0, runtime_evidence: list[dict] | None = None,
) -> dict:
    for val, name in (
        (contract_kind, "contract_kind"), (rule_id, "rule_id"), (file_path, "file_path"),
        (enclosing_qualname, "enclosing_qualname"), (boundary, "boundary"), (detail, "detail"),
    ):
        _require_non_empty_str(val, name)
    _require_non_neg_int(line, "line")
    if not isinstance(norm_snippet, str):
        raise ValueError("norm_snippet must be a str")
    evidence = [] if runtime_evidence is None else _require_dict_list(runtime_evidence, "runtime_evidence")
    fact_id = compute_fact_id("boundary_blind_spots", contract_kind, file_path, enclosing_qualname, rule_id, detail, ordinal)
    return {
        "fact_id": fact_id, "expr_hash": compute_expr_hash(norm_snippet),
        "type": "boundary_blind_spots", "contract_kind": contract_kind,
        "rule_id": rule_id, "file": file_path, "enclosing_qualname": enclosing_qualname,
        "line": line, "norm_snippet": norm_snippet, "boundary": boundary,
        "detail": detail, "runtime_evidence": evidence,
    }


def make_decision(
    fact_id: str, expr_hash: str, status: str, reason: str,
    approver: str, created_at: str, decision_fp: str | None = None,
) -> dict:
    expected_fp = compute_decision_fp(fact_id, expr_hash, status, reason, approver, created_at)
    if decision_fp is not None and decision_fp != expected_fp:
        raise ValueError("decision_fp mismatch")
    return {
        "fact_id": fact_id, "expr_hash": expr_hash, "status": status,
        "reason": reason, "approver": approver, "created_at": created_at,
        "decision_fp": expected_fp,
    }


def make_verdict(
    fact_id: str, contract_kind: str, key: str, boundary: str, verdict_kind: str,
    blocking: bool, rule_id: str, summary: str, evidence: list[str],
    confirmed_by: str, envelope_status: str, decision: dict | None = None,
) -> dict:
    for val, name in (
        (fact_id, "fact_id"), (contract_kind, "contract_kind"), (key, "key"),
        (boundary, "boundary"), (verdict_kind, "verdict_kind"), (rule_id, "rule_id"),
        (summary, "summary"),
    ):
        _require_non_empty_str(val, name)
    if not isinstance(blocking, bool):
        raise ValueError("blocking must be a bool")
    ev_list = _require_str_list(evidence, "evidence")
    _require_in_set(confirmed_by, _CONFIRMED_BY_VALUES, "confirmed_by")
    _require_in_set(envelope_status, FACT_ENVELOPE_STATUSES, "envelope_status")
    if decision is not None and not isinstance(decision, dict):
        raise ValueError("decision must be a dict or None")
    return {
        "fact_id": fact_id, "contract_kind": contract_kind, "key": key,
        "boundary": boundary, "verdict_kind": verdict_kind, "blocking": blocking,
        "rule_id": rule_id, "summary": summary, "evidence": ev_list,
        "confirmed_by": confirmed_by, "envelope_status": envelope_status,
        "decision": None if decision is None else dict(decision),
    }


def validate_pack_budget(pack: dict) -> dict:
    if not isinstance(pack, dict):
        raise ValueError("pack must be a dict")
    for key, val in pack.items():
        if isinstance(val, list) and len(val) > MAX_PACK_LIST_ITEMS:
            raise ValueError(f"pack[{key!r}] exceeds {MAX_PACK_LIST_ITEMS} items")
    encoded = json.dumps(pack, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    byte_len = len(encoded)
    if byte_len > MAX_PACK_BYTES:
        raise ValueError(f"pack exceeds {MAX_PACK_BYTES} bytes ({byte_len})")
    return {"valid": True, "bytes": byte_len}


def make_domain_envelope(
    domain_type: str, status: str, provider: str,
    unchecked: list[dict], pack: dict, facts: list[dict],
) -> dict:
    _require_in_set(domain_type, DOMAIN_TYPES, "domain_type")
    _require_in_set(status, _ENVELOPE_STATUSES, "status")
    _require_non_empty_str(provider, "provider")
    unchecked_list = _require_dict_list(unchecked, "unchecked")
    facts_list = _require_dict_list(facts, "facts")
    validate_pack_budget(pack)
    return {
        "type": domain_type, "status": status, "provider": provider,
        "unchecked": unchecked_list, "pack": dict(pack), "facts": facts_list,
    }


def make_fact_envelope(
    checked_scope: list[str], unchecked_scope: list[dict[str, str]], findings: list[dict],
    exit_status: str, packs: dict, verdicts: list[dict], coverage: dict,
) -> dict:
    checked = _require_str_list(checked_scope, "checked_scope")
    unchecked = _validate_unchecked_scope(unchecked_scope)
    if not isinstance(findings, list):
        raise ValueError("findings must be a list")
    valid_findings = [_validate_finding(item, idx) for idx, item in enumerate(findings)]
    _require_in_set(exit_status, _EXIT_STATUSES, "exit_status")
    if not isinstance(packs, dict) or not isinstance(coverage, dict):
        raise ValueError("packs and coverage must be dicts")
    valid_verdicts = _require_dict_list(verdicts, "verdicts")
    return {
        "schema_version": SCHEMA_VERSION, "source": ENVELOPE_SOURCE,
        "checked_scope": checked, "unchecked_scope": unchecked,
        "findings": valid_findings, "exit_status": exit_status,
        "packs": dict(packs), "verdicts": valid_verdicts, "coverage": dict(coverage),
    }
