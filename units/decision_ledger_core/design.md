# Design: `decision_ledger_core`

- **Target Module**: `zhiyienv/core/decision_ledger_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Upstream Imports**: `from zhiyienv.core import schema_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Constants

- `_REQUIRED_DECISION_FIELDS: tuple[str, ...]` = `("fact_id", "expr_hash", "status", "reason", "approver", "created_at", "decision_fp")`

## Functions

### 1. `_normalize_allowed_statuses(allowed_statuses: object) -> frozenset[str]` (helper)
- Validates `isinstance(allowed_statuses, (list, set, frozenset))` and `len(allowed_statuses) > 0`.
- Validates every element is a non-empty `str`.
- Raises `ValueError` on any violation; returns `frozenset(allowed_statuses)`.
- Budget: `CC = 6`, `nesting = 2`, `lines = 8`.

### 2. `_validate_entry_fields(entry: object, idx: int, allowed: frozenset[str]) -> tuple[dict | None, str | None]` (helper)
- Checks `isinstance(entry, dict)`. If not, returns `(None, f"decisions[{idx}]: entry must be a dict")`.
- Iterates `_REQUIRED_DECISION_FIELDS` and checks each `entry.get(field)` is a non-empty `str`. If any fails, returns `(None, f"decisions[{idx}]: invalid or missing {field}")`.
- Checks `entry["status"] in allowed`. If not, returns `(None, f"decisions[{idx}]: disallowed status {entry['status']!r}")`.
- Returns `(entry, None)`.
- Budget: `CC = 6`, `nesting = 2`, `lines = 11`.

### 3. `_verify_entry_fp(entry: dict, idx: int) -> str | None` (helper)
- Calls `schema_core.compute_decision_fp(entry["fact_id"], entry["expr_hash"], entry["status"], entry["reason"], entry["approver"], entry["created_at"])`.
- If `entry["decision_fp"] != expected_fp`, returns `f"decisions[{idx}]: decision_fp mismatch for {entry['fact_id']}"`.
- Otherwise returns `None`.
- Budget: `CC = 2`, `nesting = 1`, `lines = 9`.

### 4. `_process_ledger_entry(raw_entry: object, idx: int, allowed: frozenset[str], by_fact_id: dict[str, dict], details: list[str]) -> None` (helper)
- Calls `_validate_entry_fields(raw_entry, idx, allowed)`. If `err is not None`, appends `err` to `details` and returns.
- Calls `_verify_entry_fp(entry, idx)`. If `fp_err is not None`, appends `fp_err` to `details` and returns.
- Checks `fid = entry["fact_id"]`. If `fid in by_fact_id`, appends `f"decisions[{idx}]: duplicate fact_id {fid}"` to `details` and returns.
- Stores `by_fact_id[fid] = dict(entry)`.
- Budget: `CC = 4`, `nesting = 1`, `lines = 13`.

### 5. `verify_ledger_entries(decisions: list[dict], allowed_statuses: frozenset[str] | set[str] | list[str]) -> dict` (public)
- Validates `isinstance(decisions, list)` (raises `ValueError` otherwise).
- Normalizes `allowed_statuses` via `_normalize_allowed_statuses` (accepts `list`, `set`, or `frozenset` of non-empty strings; raises `ValueError` otherwise).
- Iterates `enumerate(decisions)` calling `_process_ledger_entry`.
- If `details` is non-empty, returns:
  `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "corrupted_decision_ledger", "details": details}`
- Otherwise returns:
  `{"ok": True, "exit_code": schema_core.EXIT_OK, "by_fact_id": by_fact_id}`
- Budget: `CC = 4`, `nesting = 1`, `lines = 17`.

### 6. `_classify_decision(fact_id: str, decision: dict, current_expr_hashes: dict[str, str], active: dict[str, dict], stale: list[dict]) -> None` (helper)
- If `fact_id not in current_expr_hashes`: appends `{"fact_id": fact_id, "decision": dict(decision), "stale_reason": "orphan_fact_missing"}` to `stale` and returns.
- If `decision.get("expr_hash") == current_expr_hashes[fact_id]`: sets `active[fact_id] = dict(decision)` and returns.
- Otherwise appends `{"fact_id": fact_id, "decision": dict(decision), "stale_reason": "expr_hash_changed"}` to `stale`.
- Budget: `CC = 3`, `nesting = 1`, `lines = 20`.

### 7. `reconcile_decisions(decisions_by_id: dict[str, dict], current_expr_hashes: dict[str, str]) -> dict` (public)
- Validates `isinstance(decisions_by_id, dict)` and `isinstance(current_expr_hashes, dict)` (raises `ValueError` otherwise).
- Iterates `for fact_id in sorted(decisions_by_id):`, validates `isinstance(decisions_by_id[fact_id], dict)` (raises `ValueError` otherwise), and calls `_classify_decision`.
- Returns `{"active": active, "stale_decisions": stale}` (sorted by `fact_id`).
- Budget: `CC = 5`, `nesting = 2`, `lines = 14`.
