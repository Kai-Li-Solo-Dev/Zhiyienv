# Unit Spec: `intake_receiver_core`

- **Module Path**: `zhiyienv/core/intake_receiver_core.py`
- **Layer**: Layer 0.5 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`, `rules_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-INT-01 (Ingest Bundle Validation & Policy-Delegated Record Filtering)**:
  - `receive_ingest_bundle(bundle: dict, policies: dict) -> dict`:
    - Require `isinstance(bundle, dict)` and `isinstance(policies, dict)` (raise `ValueError` otherwise).
    - Validate required envelope fields: non-empty `contract_kind` (`str`), non-empty `source_name` (`str`), `residual_taint_checked` (`bool`), and `records` (`list`). Raise `ValueError` on missing/invalid envelope fields or if `contract_kind not in policies`.
    - Delegate every record to `policies[contract_kind]["filter_ingest_record"](record, source_name)` (returns `None` to drop, or a dict `{"action": "consumer"|"provider"|"evidence_only", "fact": ... | "evidence": ...}`).
    - Return `{"contract_kind": ..., "source_name": ..., "residual_taint_checked": bool, "consumers": [...], "providers": [...], "runtime_evidence": [...], "unchecked": [] if residual_taint_checked else [{"item": f"ingest:{source_name}", "reason": "residual_taint_checked=false"}]}`.

- **SPEC-INT-02 (Static + Ingest Merge & Scoped Deduplication)**:
  - `merge_intake(static_batches: list[dict], ingest_results: list[dict]) -> dict`:
    - Validate both inputs are lists of dicts (raise `ValueError` otherwise).
    - Merge `consumers`, `providers`, `blind_spots` from `static_batches` and `ingest_results`, deduplicating strictly by `fact_id` (first-seen wins, preserving deterministic order).
    - Collect `runtime_evidence` entries and `unchecked` disclosures without ever clearing static `blind_spots` when `residual_taint_checked` is `False`.
    - Return `{"consumers": [...], "providers": [...], "blind_spots": [...], "runtime_evidence": [...], "unchecked": [...]}`.
