# Design: `report_render_core`

- **Module**: `zhiyienv/core/report_render_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Imports**: `from __future__ import annotations`, `from zhiyienv.core import schema_core`

## Public API & Exact Contracts
1. `verdicts_to_findings(verdicts: list[dict]) -> list[dict]`:
   - Emits `{"logical_id": v["fact_id"], "summary": v["summary"], "evidence": {"items": list(v["evidence"])}, "confirmed_by": v["confirmed_by"], "status": v["envelope_status"]}` (Zhiyi-compatible `dict` `evidence`).
2. `render_fact_envelope(verdicts, packs, coverage, checked_scope, unchecked_scope, exit_code) -> dict`:
   - `unchecked_scope` is `list[dict[str, str]]` (`[{"item": ..., "reason": ...}]`).
3. `render_error_envelope(exit_code, error_message, checked_scope=None) -> dict`:
   - Emits `unchecked_scope=[{"item": schema_core.ENVELOPE_SOURCE, "reason": error_message}]`.
4. `render_text_report(verdicts, coverage, exit_code, command="check") -> str`:
   - `_classify_verdict_bucket(v)` classifies every verdict into the 6 `_COUNT_KEYS` buckets (`sum == len(verdicts)`).
   - `_format_coverage(coverage)`: formats `f"{k}={len(v)}"` when `isinstance(v, list)` else `f"{k}={v}"` (compact single-line summary, never dumping raw file lists).
