from __future__ import annotations

from zhiyienv.core import schema_core

_REQUIRED_DECISION_FIELDS: tuple[str, ...] = (
    "fact_id",
    "expr_hash",
    "status",
    "reason",
    "approver",
    "created_at",
    "decision_fp",
)


def _normalize_allowed_statuses(allowed_statuses: object) -> frozenset[str]:
    if not isinstance(allowed_statuses, (list, set, frozenset)) or not allowed_statuses:
        raise ValueError(
            "allowed_statuses must be a non-empty list, set, or frozenset"
        )
    for item in allowed_statuses:
        if not isinstance(item, str) or not item:
            raise ValueError("allowed_statuses must contain non-empty strings")
    return frozenset(allowed_statuses)


def _validate_entry_fields(
    entry: object, idx: int, allowed: frozenset[str]
) -> tuple[dict | None, str | None]:
    if not isinstance(entry, dict):
        return None, f"decisions[{idx}]: entry must be a dict"
    for field in _REQUIRED_DECISION_FIELDS:
        val = entry.get(field)
        if not isinstance(val, str) or not val:
            return None, f"decisions[{idx}]: invalid or missing {field}"
    if entry["status"] not in allowed:
        return None, f"decisions[{idx}]: disallowed status {entry['status']!r}"
    return entry, None


def _verify_entry_fp(entry: dict, idx: int) -> str | None:
    expected_fp = schema_core.compute_decision_fp(
        entry["fact_id"],
        entry["expr_hash"],
        entry["status"],
        entry["reason"],
        entry["approver"],
        entry["created_at"],
    )
    if entry["decision_fp"] != expected_fp:
        return f"decisions[{idx}]: decision_fp mismatch for {entry['fact_id']}"
    return None


def _process_ledger_entry(
    raw_entry: object,
    idx: int,
    allowed: frozenset[str],
    by_fact_id: dict[str, dict],
    details: list[str],
) -> None:
    entry, err = _validate_entry_fields(raw_entry, idx, allowed)
    if err is not None:
        details.append(err)
        return
    fp_err = _verify_entry_fp(entry, idx)  # type: ignore[arg-type]
    if fp_err is not None:
        details.append(fp_err)
        return
    fid = entry["fact_id"]  # type: ignore[index]
    if fid in by_fact_id:
        details.append(f"decisions[{idx}]: duplicate fact_id {fid}")
        return
    by_fact_id[fid] = dict(entry)  # type: ignore[arg-type]


def verify_ledger_entries(
    decisions: list[dict],
    allowed_statuses: frozenset[str] | set[str] | list[str],
) -> dict:
    if not isinstance(decisions, list):
        raise ValueError("decisions must be a list")
    allowed = _normalize_allowed_statuses(allowed_statuses)
    by_fact_id: dict[str, dict] = {}
    details: list[str] = []
    for idx, raw_entry in enumerate(decisions):
        _process_ledger_entry(raw_entry, idx, allowed, by_fact_id, details)
    if details:
        return {
            "ok": False,
            "exit_code": schema_core.EXIT_SYSTEM_ERROR,
            "error": "corrupted_decision_ledger",
            "details": details,
        }
    return {"ok": True, "exit_code": schema_core.EXIT_OK, "by_fact_id": by_fact_id}


def _classify_decision(
    fact_id: str,
    decision: dict,
    current_expr_hashes: dict[str, str],
    active: dict[str, dict],
    stale: list[dict],
) -> None:
    if fact_id not in current_expr_hashes:
        stale.append({
            "fact_id": fact_id,
            "decision": dict(decision),
            "stale_reason": "orphan_fact_missing",
        })
        return
    if decision.get("expr_hash") == current_expr_hashes[fact_id]:
        active[fact_id] = dict(decision)
        return
    stale.append({
        "fact_id": fact_id,
        "decision": dict(decision),
        "stale_reason": "expr_hash_changed",
    })


def reconcile_decisions(
    decisions_by_id: dict[str, dict], current_expr_hashes: dict[str, str]
) -> dict:
    if not isinstance(decisions_by_id, dict) or not isinstance(
        current_expr_hashes, dict
    ):
        raise ValueError("decisions_by_id and current_expr_hashes must be dicts")
    active: dict[str, dict] = {}
    stale: list[dict] = []
    for fact_id in sorted(decisions_by_id):
        decision = decisions_by_id[fact_id]
        if not isinstance(decision, dict):
            raise ValueError(f"decisions_by_id[{fact_id!r}] must be a dict")
        _classify_decision(fact_id, decision, current_expr_hashes, active, stale)
    return {"active": active, "stale_decisions": stale}
