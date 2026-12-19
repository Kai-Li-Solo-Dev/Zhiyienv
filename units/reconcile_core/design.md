# Design: `reconcile_core`

- **Module Path**: `zhiyienv/core/reconcile_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, **Zero `env_var` logic**, **Zero Layer 1 imports**)
- **Dependencies**: `zhiyienv.core.schema_core`, `zhiyienv.core.coverage_gate_core`, `zhiyienv.core.decision_ledger_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Overview

`reconcile_core` is the generic, policy-driven reconciliation engine in Layer 2. It enforces coverage and decision-ledger pre-gates, executes per-`contract_kind` policies via dependency injection, converts every blind spot (regardless of `runtime_evidence`, per `HD-ENV-4`) into a blocking `needs-info` verdict, overlays active human decisions, emits blocking verdicts for stale/orphan decisions, deduplicates verdicts by `fact_id`, and computes the final `exit_code`.

## Architectural Constraints

- **Zero Layer 1 imports**: Must NOT import any module from `zhiyienv.readers.*` or any I/O layer.
- **Zero `env_var`-specific logic**: All domain-specific matching, runtime evidence attachment, and allowed decision statuses come from the injected `policies` dict.

## Public API

### `reconcile_contracts(consumers: list[dict], providers: list[dict], blind_spots: list[dict], runtime_evidence: list[dict], coverage: dict, decisions: list[dict], policies: dict, mode: str = "service", contract_configs: dict | None = None) -> dict`

1. **Input Validation (`_validate_reconcile_inputs`)**:
   - Validate `consumers`, `providers`, `blind_spots`, `runtime_evidence`, `decisions` are `list[dict]` (raise `ValueError`).
   - Validate `coverage` and `policies` are `dict`, `mode` is non-empty `str`, and `contract_configs` is `dict | None` (raise `ValueError`).
2. **Coverage Pre-Gate**:
   - Call `cov_check = coverage_gate_core.verify_coverage(coverage)`.
   - If `not cov_check["ok"]`, return immediately:
     `{"ok": False, "exit_code": cov_check["exit_code"], "error": cov_check["error"], "coverage_check": cov_check}`.
3. **Decision Ledger Pre-Gate (`_verify_ledger`)**:
   - Collect the union of `allowed_decision_statuses` across all `policies.values()`.
   - If `allowed_statuses` is empty and `decisions` is empty, `decisions_by_id = {}`.
   - If `allowed_statuses` is empty and `decisions` is non-empty, return `exit_code = 3` (`"corrupted_decision_ledger"`).
   - Otherwise call `decision_ledger_core.verify_ledger_entries(decisions, allowed_statuses)`.
   - If `not ledger_check["ok"]`, return:
     `{"ok": False, "exit_code": ledger_check["exit_code"], "error": ledger_check["error"], "details": ledger_check["details"], "coverage_check": cov_check}`.
4. **Per-`contract_kind` Policy Execution (`_collect_contract_kinds`, `_run_kind_policy`)**:
   - Collect sorted union of `contract_kind` values across `consumers`, `providers`, `blind_spots`, and `policies.keys()`.
   - For each `contract_kind`:
     - Require `policy = policies.get(contract_kind)` to be a `dict` (raise `ValueError` if missing).
     - Filter `kind_consumers`, `kind_providers`, `kind_blind_spots` by `item.get("contract_kind") == contract_kind`.
     - If `callable(policy.get("attach_runtime_evidence"))`:
       `attached_bs = list(policy["attach_runtime_evidence"](kind_blind_spots, runtime_evidence))`
       Else: `attached_bs = list(kind_blind_spots)`.
     - Append `attached_bs` to `attached_all_blind_spots`.
     - `kind_cfg = (contract_configs or {}).get(contract_kind, {})`.
     - **Callable DI & JSON-serializable `static_verdicts` fallback**:
       - If `callable(policy.get("classify_verdicts"))`:
         `raw_verdicts = list(policy["classify_verdicts"](kind_consumers, kind_providers, attached_bs, mode, kind_cfg))`
       - Else if `"static_verdicts"` in `policy`:
         `raw_verdicts = [dict(v) for v in policy["static_verdicts"]]`
       - Else raise `ValueError`.
     - For each `bs` in `attached_bs`: ALWAYS emit a blocking verdict via `_make_blind_spot_verdict(bs)` (`verdict_kind="blind_spot"`, `blocking=True`, `confirmed_by="unchecked"`, `envelope_status="needs-info"`) — **including blind spots that have non-empty `runtime_evidence`** (`HD-ENV-4`: runtime evidence attaches as context only and NEVER auto-clears a static blind spot; only an active human `decision` in `decisions` clears a blind spot).
5. **Decision Reconciliation & Overlay (`_collect_expr_hashes`, `_apply_active_decision`, `_make_stale_decision_verdict`)**:
   - Build `current_expr_hashes: dict[str, str]` mapping `fact_id -> expr_hash` from all `consumers`, `providers`, and `attached_all_blind_spots`.
   - Call `rec = decision_ledger_core.reconcile_decisions(decisions_by_id, current_expr_hashes)`.
   - For each verdict in `raw_verdicts + blind_spot_verdicts`:
     - If `verdict["fact_id"]` is in `rec["active"]`, overlay:
       - `blocking = False`
       - `envelope_status = "rejected" if dec["status"] == "ignored_optional" else "confirmed"`
       - `decision = dict(dec)`
   - For each `sd` in `rec["stale_decisions"]`:
     - Emit a blocking verdict via `_make_stale_decision_verdict(sd)` (`contract_kind="decision_ledger"`, `boundary="decision_ledger"`, `verdict_kind="stale_decision"`, `blocking=True`, `rule_id=sd["stale_reason"]`, `confirmed_by="rule"`, `envelope_status="open"`, `decision=sd["decision"]`).
6. **Deduplication & Exit Code (`_dedupe_verdicts`)**:
   - Deduplicate verdicts by `fact_id` into a single canonical list (first-seen order for normal/blind-spot verdicts; stale-decision verdicts overwrite an existing entry only if the existing entry had `blocking=False`, ensuring stale decisions are never masked).
   - `exit_code = schema_core.EXIT_GATE_BLOCK if any(v["blocking"] for v in verdicts) else schema_core.EXIT_OK`.
   - Return `{"ok": True, "exit_code": exit_code, "verdicts": verdicts, "blind_spots": attached_all_blind_spots, "stale_decisions": rec["stale_decisions"], "coverage_check": cov_check}`.
