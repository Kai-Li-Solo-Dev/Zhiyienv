# Design: `zhiyienv/core/schema_core.py`

## Overview
- **Module Path**: `zhiyienv/core/schema_core.py`
- **Layer**: Layer 0 (Pure Python 3.11+ stdlib, zero I/O, zero external dependencies)
- **Per-Function Budget**: `CC <= 4` (limit `6`), `nesting <= 1` (limit `3`), `lines <= 19` (limit `25`), total `<= 350` lines.

## SPEC-SCH-01: Constants
- `SCHEMA_VERSION = "1.0.0"`, `ENVELOPE_SOURCE = "zhiyienv"`, `MAX_WALKED_ENTRIES = 10_000`, `MAX_FILE_BYTES = 2 * 1024 * 1024`
- `FACT_ENVELOPE_STATUSES = frozenset({"open", "confirmed", "rejected", "needs-info"})`
- `TARGET_KINDS = frozenset({"repo_target", "external_binary", "dynamic_target"})`
- `EXIT_OK = 0`, `EXIT_GATE_BLOCK = 1`, `EXIT_USAGE_ERROR = 2`, `EXIT_SYSTEM_ERROR = 3`

## SPEC-SCH-02: Hashing & Normalization
- `normalize_snippet(text: str) -> str`: validates `isinstance(text, str)`, returns `" ".join(text.split())`.
- `compute_fact_id(fact_type, file_path, enclosing_qualname, kind, key, ordinal=0) -> str`: validates non-empty strings + `ordinal >= 0` (rejecting `bool`), hashes `f"{fact_type}|{file_path}|{enclosing_qualname}|{kind}|{key}"` (plus `f"#{ordinal}"` when `ordinal > 0`) with `SHA-1[:12]`. Line numbers excluded.
- `compute_expr_hash(norm_snippet: str) -> str`: validates `str`, returns `SHA-1[:12]`.
- `compute_decision_fp(fact_id, expr_hash, status, reason, approver, created_at) -> str`: validates non-empty strings (including human decision `status`), hashes canonical JSON (`sort_keys=True, separators=(",", ":")`) with `SHA-256[:16]`.

## SPEC-SCH-03: Record Builders (Pure Dicts)
- `make_consumer(...)`: `fact_type="consumer"`, computes `fact_id` + `expr_hash`, copies `metadata` (default `{}`).
- `make_provider(...)`: `fact_type="provider"`, computes `fact_id` + `expr_hash`, copies `metadata` (default `{}`).
- `make_launch_edge(...)`: validates `target_kind in TARGET_KINDS`, non-empty `source_scope`/`target_ref`/`file_path`/`enclosing_qualname`, `bool` `inherits_env`; `fact_type="launch_edge"`, `fact_id` over `("launch_edge", file_path, enclosing_qualname, target_kind, target_ref, ordinal)`.
- `make_blind_spot(...)`: validates non-empty strings + `line >= 1` + `ordinal >= 0` + optional `list` `runtime_evidence`; `fact_type="blind_spot"`, `fact_id` over `("blind_spot", file_path, enclosing_qualname, rule_id, scope_id, ordinal)`.
- `make_decision(...)`: validates non-empty strings; computes `decision_fp` when `None`.
- `make_verdict(...)`: validates `blocking: bool`, `evidence: list[str]`, `envelope_status in FACT_ENVELOPE_STATUSES`, optional `decision: dict`.
