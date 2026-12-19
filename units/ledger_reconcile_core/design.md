# Design: `zhiyienv/core/ledger_reconcile_core.py`

- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib `os.path.basename` only)
- **Dependencies**: `schema_core`, `rules_core`, `execution_graph_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API
1. `parse_trace_bundle(raw_bundle: dict, strict_third_party_env: bool = False) -> dict` (`SPEC-LRC-02`):
   - Validates 8-field `Zhiyiline` schema (`key`, `caller_file`, `caller_line`, `caller_qualname`, `origin_kind`, `was_set`, `has_default`, `default_value`).
   - Drops `stdlib_or_runner`; marks `third_party_sdk` `advisory=True` unless `was_set=True` or `strict_third_party_env=True`; keeps `repo_code` with `advisory=False`.
   - Returns `{"runtime_consumers": list[dict], "trace_errors": list[str]}`.
2. `attach_runtime_evidence(blind_spots: list[dict], runtime_consumers: list[dict]) -> list[dict]` (`SPEC-LRC-02`):
   - Attaches matching `file_path` runtime observations to `runtime_evidence[]` on static blind spots WITHOUT auto-clearing them.
3. `validate_decision_records(raw_records: list[dict]) -> tuple[list[dict], list[str]]` (`SPEC-LRC-01`):
   - Validates `status in rules_core.ALLOWED_DECISION_STATUSES` and `decision_fp == schema_core.compute_decision_fp(...)`.
4. `reconcile_env_graph(consumers, providers, blind_spots, exec_graph, decisions, mode="service", strict_test_env=False, runtime_consumers=None) -> dict` (`SPEC-LRC-03`):
   - Uses `execution_graph_core.provider_reaches_consumer(exec_graph, p, c)` and `execution_graph_core.scope_launches_external(exec_graph, p["scope_id"])`.
   - Exempts `rules_core.is_os_builtin_key(key)` and `rules_core.is_frontend_build_key(key)`.
   - Evaluates `missing_provider`, `default_conflict`, `unused_provider` (downgraded to `blocking=False`, `confirmed_by="unchecked"`, `envelope_status="needs-info"` when blind spots exist; exempt when `scope_launches_external`), and `blind_spot` (always blocking unless decided).
   - Overlays decisions matching `fact_id` + `expr_hash` (`blocking=False`, `confirmed_by="rule"`, `envelope_status="confirmed"`), flagging `expr_hash` mismatch or orphan decisions in `stale_decisions` + blocking `stale_decision` verdict.
   - Returns `{"verdicts": list[dict], "stale_decisions": list[dict], "has_blocking": bool}`.
