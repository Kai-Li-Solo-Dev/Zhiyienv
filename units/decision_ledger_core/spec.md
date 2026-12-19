# Unit Spec: `decision_ledger_core`

- **Module Path**: `zhiyienv/core/decision_ledger_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-DEC-01 (Ledger Integrity Verification)**:
  - `verify_ledger_entries(decisions: list[dict], allowed_statuses: frozenset[str] | set[str]) -> dict`:
    - Validate `isinstance(decisions, list)` and non-empty `allowed_statuses` (raise `ValueError` otherwise).
    - For each entry, validate required fields (`fact_id`, `expr_hash`, `status`, `reason`, `approver`, `created_at`, `decision_fp`), verify `status in allowed_statuses`, and verify `decision_fp == schema_core.compute_decision_fp(...)`.
    - On any fingerprint mismatch or corrupted entry, return `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "corrupted_decision_ledger", "details": [...]}`.
    - On duplicate `fact_id`, reject as corrupted (`EXIT_SYSTEM_ERROR`).
    - Return `{"ok": True, "exit_code": schema_core.EXIT_OK, "by_fact_id": {fact_id: entry}}`.

- **SPEC-DEC-02 (Overlay, Staleness & Orphan Detection)**:
  - `reconcile_decisions(decisions_by_id: dict[str, dict], current_expr_hashes: dict[str, str]) -> dict`:
    - Validate both arguments are `dict` (raise `ValueError` otherwise).
    - Partition decisions into:
      - `active`: `fact_id in current_expr_hashes` AND `decision["expr_hash"] == current_expr_hashes[fact_id]`.
      - `stale_decisions`: list of dicts, each carrying `fact_id`, `decision`, and `stale_reason`:
        - `"expr_hash_changed"` when `fact_id in current_expr_hashes` and `decision["expr_hash"] != current_expr_hashes[fact_id]`.
        - `"orphan_fact_missing"` when `fact_id not in current_expr_hashes` (e.g. function renamed or file moved/deleted).
    - Return `{"active": active_dict, "stale_decisions": sorted_stale_list}` (sorted by `fact_id`).
