# Unit Spec: `reconcile_core`

- **Module Path**: `zhiyienv/core/reconcile_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`, `coverage_gate_core`, `decision_ledger_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-REC-01 (Generic Policy-Driven Reconciliation & Decision Overlay)**:
  - `reconcile_contracts(consumers: list[dict], providers: list[dict], blind_spots: list[dict], runtime_evidence: list[dict], coverage: dict, decisions: list[dict], policies: dict, mode: str = "service", contract_configs: dict | None = None) -> dict`:
    - First run `coverage_gate_core.verify_coverage(coverage)`; if not `ok`, return immediately with its `exit_code` (`2` or `3`) and `error`.
    - Collect union of `allowed_decision_statuses` across `policies` and verify `decisions` via `decision_ledger_core.verify_ledger_entries(...)`; if not `ok`, return `exit_code = 3` (`corrupted_decision_ledger`).
    - For each `contract_kind` present in inputs or `policies`:
      - Call `policy["attach_runtime_evidence"](kind_blind_spots, runtime_evidence)` if present.
      - Call `policy["classify_verdicts"](kind_consumers, kind_providers, attached_blind_spots, mode, kind_cfg)` to obtain raw verdicts.
      - Emit one `boundary_blind_spot` verdict (`verdict_kind="blind_spot"`, `blocking=True`, `confirmed_by="unchecked"`, `envelope_status="needs-info"`) for EVERY blind spot in `attached_blind_spots` — **including blind spots that have non-empty `runtime_evidence`** (`HD-ENV-4`: runtime evidence attaches as context only and NEVER auto-clears a static blind spot; only an active human `decision` in `decisions` clears a blind spot).
    - Reconcile decisions against all current `fact_id -> expr_hash` entries via `decision_ledger_core.reconcile_decisions(...)`:
      - Active decision overlays matching verdict: `blocking=False`, `envelope_status = "rejected" if status == "ignored_optional" else "confirmed"`, attach `decision`.
      - Each stale/orphan decision emits a blocking verdict (`verdict_kind="stale_decision"`, `blocking=True`, `confirmed_by="rule"`, `envelope_status="open"`, citing `stale_reason`).
    - Deduplicate verdicts by `fact_id` (single canonical list) and compute `exit_code` (`1` if any verdict has `blocking=True`, else `0`).
    - Return `{"ok": True, "exit_code": exit_code, "verdicts": verdicts, "blind_spots": attached_all_blind_spots, "stale_decisions": stale_decisions, "coverage_check": cov_check}`.
