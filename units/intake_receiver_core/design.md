# Design: `intake_receiver_core`

- **Module**: `zhiyienv/core/intake_receiver_core.py`
- **Layer**: Layer 0.5 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `zhiyienv.core.schema_core`, `zhiyienv.core.rules_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Data Contracts

### 1. `receive_ingest_bundle(bundle: dict, policies: dict) -> dict`
- **Envelope validation**:
  - `bundle` and `policies` must be `dict` (else `ValueError`).
  - `contract_kind`: non-empty `str`, and `contract_kind in policies` (else `ValueError`).
  - `source_name`: non-empty `str` (else `ValueError`).
  - `residual_taint_checked`: `bool` (`isinstance(..., bool)`, else `ValueError`).
  - `records`: `list` (else `ValueError`).
- **Policy delegation**:
  - `policy = policies[contract_kind]` must be a `dict` (else `ValueError`).
  - Supports two forms for `policy`:
    1. Production callable: `policy["filter_ingest_record"]` is a Python `callable(record, source_name) -> dict | None`.
    2. JSON-serializable passthrough/identity mode (for unit testing without Python callables): `policy.get("mode") == "identity"` or `policy.get("filter_ingest_record") == "passthrough"`. In this mode, `None` records are dropped (`None`), and `dict` records with `"action"` in `("consumer", "provider", "evidence_only")` are returned as `dict(record)` (raising `ValueError` otherwise).
  - Each non-`None` filter result must be a `dict` with `"action"`:
    - `"consumer"`: requires `fact` (`dict`) -> appended to `consumers`; if optional `evidence` (`dict`) is present, also appended to `runtime_evidence`.
    - `"provider"`: requires `fact` (`dict`) -> appended to `providers`; if optional `evidence` (`dict`) is present, also appended to `runtime_evidence`.
    - `"evidence_only"`: requires `evidence` (`dict`) -> appended to `runtime_evidence`.
    - Any other action raises `ValueError`.
- **Unchecked disclosure**:
  - `unchecked` is `[]` when `residual_taint_checked is True`, otherwise `[{"item": f"ingest:{source_name}", "reason": "residual_taint_checked=false"}]`.
- **Return shape**:
  ```python
  {
      "contract_kind": contract_kind,
      "source_name": source_name,
      "residual_taint_checked": residual_taint_checked,
      "consumers": consumers,
      "providers": providers,
      "runtime_evidence": runtime_evidence,
      "unchecked": unchecked,
  }
  ```

### 2. `merge_intake(static_batches: list[dict], ingest_results: list[dict]) -> dict`
- **Validation**:
  - Both `static_batches` and `ingest_results` must be `list` where every element is a `dict` (else `ValueError`).
- **Scoped deduplication & preservation**:
  - Iterates `static_batches` first, then `ingest_results` in deterministic order.
  - Merges `consumers`, `providers`, and `blind_spots`, deduplicating each list strictly by `fact["fact_id"]` (non-empty `str`, else `ValueError`); first-seen wins.
  - Collects `runtime_evidence` and `unchecked` disclosures (each must be a `list` of `dict` when present, else `ValueError`).
  - Never clears static `blind_spots` regardless of `residual_taint_checked`.
- **Return shape**:
  ```python
  {
      "consumers": consumers,
      "providers": providers,
      "blind_spots": blind_spots,
      "runtime_evidence": runtime_evidence,
      "unchecked": unchecked,
  }
  ```

## Function Breakdown
- `_require_non_empty_str(value, name)`: validates non-empty `str`.
- `_validate_bundle_envelope(bundle, policies)`: validates envelope and returns `(contract_kind, source_name, residual_taint_checked, records)`.
- `_passthrough_filter(record, source_name)`: identity/passthrough record handler for JSON-serializable policy dicts.
- `_resolve_policy_filter(policy)`: returns the callable filter or `_passthrough_filter`.
- `_apply_filter_result(result, consumers, providers, runtime_evidence)`: routes filter output into output lists.
- `receive_ingest_bundle(bundle, policies)`: public entrypoint for `SPEC-INT-01`.
- `_validate_batch_list(batches, name)`: validates `list[dict]`.
- `_extend_dedup_facts(dest, seen, items, field_name)`: deduplicates facts by `fact_id` preserving first-seen order.
- `_extend_list_dicts(dest, items, field_name)`: validates and appends `list[dict]` entries.
- `_merge_batch(batch, acc, seen)`: merges a single batch into accumulators.
- `merge_intake(static_batches, ingest_results)`: public entrypoint for `SPEC-INT-02`.
