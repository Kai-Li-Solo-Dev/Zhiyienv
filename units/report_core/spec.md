# Unit Spec: `report_core`

- **Module Path**: `zhiyienv/core/report_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RPT-01 (Canonical `Zhiyi` `FactEnvelope` & Error Envelope Builders)**:
  - `build_fact_envelope(checked_files: list[str], unchecked_items: list[dict[str, str]], verdicts: list[dict], blind_spots: list[dict]) -> dict`:
    - Returns `{"source": "zhiyienv", "schema_version": "1.0.0", "checked_scope": list[str], "unchecked_scope": list[dict[str, str]], "findings": list[dict]}`.
    - Excludes `verdict_kind == "aligned"`, deduplicates `blind_spots` by `logical_id`, wraps bare list `evidence` as `{"items": [...]}`, enforces `confirmed_by in {"rule", "unchecked"}` and `status in FACT_ENVELOPE_STATUSES`.
  - `build_error_envelope(error_code: str, message: str, item: str = "cli") -> dict`: raises `ValueError` on empty `error_code`/`message`; returns valid `FactEnvelope` for exit 2 / exit 3 failures.
- **SPEC-RPT-02 (Text Report & Non-Blocking Inventory Renderer)**:
  - `render_text_report(envelope: dict, mode: str, has_blocking: bool) -> str`: concise count-based summary (`Scope: checked=N, unchecked=M, findings=K`); `mode == "inventory"` always renders `status: inventory`.
  - `render_inventory(consumers: list[dict], providers: list[dict], launch_edges: list[dict], blind_spots: list[dict]) -> dict`: returns non-blocking (`blocking: False`) structured summary with `counts`, sorted unique `keys`, sorted unique `scopes`, and raw entity lists.
