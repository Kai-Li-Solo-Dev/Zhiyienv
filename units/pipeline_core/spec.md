# Unit Spec: `pipeline_core`

- **Module Path**: `zhiyienv/core/pipeline_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`, `rules_core`, `intake_receiver_core`, `domain_types_core`, `reconcile_core`, `report_render_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-PIP-01 (Generic End-to-End Pipeline Orchestration via DI)**:
  - `run_check_pipeline(file_records: list[dict], coverage: dict, raw_config: dict, decisions: list[dict], ingest_bundles: list[dict], extractors: list[dict], policies: dict, mode: str = "service", command: str = "check") -> dict`:
    - Validate inputs (`file_records`, `coverage`, `raw_config`, `decisions`, `ingest_bundles`, `extractors`, `policies`, `mode`, `command in ("check", "inventory")`).
    - Validate `raw_config` via `rules_core.validate_config` (passing contract validators extracted from `policies`); on `ValueError`, return `{"exit_code": 2, "envelope": render_error_envelope(2, str(exc)), "text": ..., "catalog": None}`.
    - Execute matching `extractors` over `file_records` (recording any `parse_error` into a copied `coverage["parse_error"]` and removing from `scanned` so coverage conservation holds!).
    - Ingest all `ingest_bundles` via `intake_receiver_core.receive_ingest_bundle(bundle, policies)` (on `ValueError`, return `exit_code = 2` error envelope).
    - Merge static + ingested via `intake_receiver_core.merge_intake(...)`.
    - Reconcile via `reconcile_core.reconcile_contracts(...)`; if not `ok`, return error envelope with its `exit_code` (`2` or `3`).
    - Materialize Domain Types & 4 KB packs via `domain_types_core.materialize_domain_types(...)` into `catalog = {"schema_version": schema_core.SCHEMA_VERSION, "types": domain_types}`.
    - Build `unchecked_scope` as `list[dict[str, str]]` where every entry is `{"item": non_empty_str, "reason": non_empty_str}` (exact `Zhiyi` `FactEnvelope` shape: from `merged["unchecked"]` plus coverage buckets `unsupported`, `parse_error`, `unreadable`; do NOT dump `excluded_dirs_files` into `unchecked_scope` or if included keep `{item, reason}` — specifically emit `{"item": path, "reason": bucket_or_reason}` for `unsupported`, `parse_error`, `unreadable`, and `merged["unchecked"]`, while `excluded_dirs_files` stays tracked in `coverage` without polluting `unchecked_scope`!).
    - For `command == "inventory"`, force `exit_code = 0` (when no usage/system error occurred).
    - Render both `envelope = report_render_core.render_fact_envelope(...)` and `text = report_render_core.render_text_report(...)`.
    - Return `{"exit_code": exit_code, "envelope": envelope, "text": text, "catalog": catalog}`.
