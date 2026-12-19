# Unit Spec: `ledger_reconcile_core`

- **Module Path**: `zhiyienv/core/ledger_reconcile_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`, `rules_core`, `execution_graph_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-LRC-01 (Decision Ledger Verification)**:
  - `validate_decision_records(raw_records: list[dict]) -> tuple[list[dict], list[str]]`: validates `status in rules_core.ALLOWED_DECISION_STATUSES` and `decision_fp == schema_core.compute_decision_fp(...)`, returning `(valid_decisions, validation_errors)`.
- **SPEC-LRC-02 (Stateless Runtime Trace Intake — `HD-V2-3`)**:
  - `parse_trace_bundle(raw_bundle: dict, strict_third_party_env: bool = False) -> dict`: validates 8-field `Zhiyiline` trace records, drops `stdlib_or_runner`, marks `third_party_sdk` `advisory=True` unless `was_set=True` or `strict_third_party_env=True`, returns `{"runtime_consumers": list[dict], "trace_errors": list[str]}`.
  - `attach_runtime_evidence(blind_spots: list[dict], runtime_consumers: list[dict]) -> list[dict]`: attaches matching `file_path` observations to `blind_spot["runtime_evidence"]` WITHOUT auto-clearing static blind spots.
- **SPEC-LRC-03 (Graph-Aware Reconciliation & Mode Semantics — `HD-V2-2`, `HD-V2-4`)**:
  - `reconcile_env_graph(consumers: list[dict], providers: list[dict], blind_spots: list[dict], exec_graph: dict, decisions: list[dict], mode: str = "service", strict_test_env: bool = False, runtime_consumers: list[dict] | None = None) -> dict`:
    - Exempts `rules_core.is_os_builtin_key(key)` and `rules_core.is_frontend_build_key(key)`.
    - Evaluates `missing_provider`, `default_conflict`, `unused_provider` (exempt when `execution_graph_core.scope_launches_external(exec_graph, scope_id)` is `True`; downgraded to non-blocking `unchecked`/`needs-info` when blind spots exist), and `blind_spot`.
    - Overlays matching decisions (`fact_id` + `expr_hash`) and flags `expr_hash` mismatch or orphan decisions in `stale_decisions` + blocking `stale_decision` verdict.
    - Returns `{"verdicts": list[dict], "stale_decisions": list[dict], "has_blocking": bool}`.
