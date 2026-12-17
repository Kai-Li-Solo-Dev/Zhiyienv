# Design: `zhiyienv/core/report_core.py`

## Overview
- **Module**: `zhiyienv/core/report_core.py` (Layer 2, pure Python 3.11+ stdlib, zero I/O)
- **Dependencies**: `zhiyienv.core.schema_core` (`ENVELOPE_SOURCE`, `SCHEMA_VERSION`, `FACT_ENVELOPE_STATUSES`)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API (`SPEC-RPT-01`, `SPEC-RPT-02`)
1. `build_fact_envelope(checked_files, unchecked_items, verdicts, blind_spots) -> dict`:
   - `source = "zhiyienv"`, `schema_version = "1.0.0"`, `checked_scope` (non-empty stripped strings), `unchecked_scope` (every entry `{"item": non_empty_str, "reason": non_empty_str}`), `findings` (excludes `verdict_kind == "aligned"`, deduplicates `blind_spots` by `logical_id`, enforces `evidence` as `dict` wrapping bare lists as `{"items": [...]}`, `confirmed_by` in `{"rule", "unchecked"}`, `status` in `{"open", "confirmed", "rejected", "needs-info"}`).
2. `build_error_envelope(error_code: str, message: str, item: str = "cli") -> dict`: valid `FactEnvelope` for exit 2 / exit 3 failures (raises `ValueError` if `error_code` or `message` is empty).
3. `render_text_report(envelope: dict, mode: str, has_blocking: bool) -> str`: concise count-based text report (`Scope: checked=N, unchecked=M, findings=K`); `mode == "inventory"` always renders `status: inventory`.
4. `render_inventory(consumers: list[dict], providers: list[dict], launch_edges: list[dict], blind_spots: list[dict]) -> dict`: non-blocking (`blocking: False`) structured summary with `counts`, sorted unique `keys`, sorted unique `scopes`, and raw entity lists.
