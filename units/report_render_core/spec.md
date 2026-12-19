# Unit Spec: `report_render_core`

- **Module Path**: `zhiyienv/core/report_render_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RPT-01 (Canonical Verdict -> Zhiyi-Compatible `FactEnvelope` JSON Renderer)**:
  - `verdicts_to_findings(verdicts: list[dict]) -> list[dict]`:
    - Validate `isinstance(verdicts, list)`. Convert every non-aligned verdict into a `Zhiyi`-compatible `FactEnvelope` finding `{logical_id: v["fact_id"], summary: v["summary"], evidence: {"items": list(v["evidence"])}, confirmed_by: v["confirmed_by"], status: v["envelope_status"]}` (note: `evidence` MUST be a `dict` so `Zhiyi`'s `fact_envelope_core.normalize_finding` accepts it!).
    - Skip verdicts with `verdict_kind == "aligned"`.
  - `render_fact_envelope(verdicts: list[dict], packs: dict, coverage: dict, checked_scope: list[str], unchecked_scope: list[dict[str, str]], exit_code: int) -> dict`:
    - Map `exit_code` (`0 -> "clean"`, `1 -> "gate_block"`, `2 -> "usage_or_contract_error"`, `3 -> "system_error"`; raise `ValueError` for other codes).
    - Build and return `schema_core.make_fact_envelope(...)`.
  - `render_error_envelope(exit_code: int, error_message: str, checked_scope: list[str] | None = None) -> dict`:
    - Require `exit_code in (2, 3)` and non-empty `error_message` (raise `ValueError` otherwise).
    - Return valid `FactEnvelope` with `findings=[]` and `unchecked_scope=[{"item": schema_core.ENVELOPE_SOURCE, "reason": error_message}]` (exact `Zhiyi` `{item, reason}` object shape!).

- **SPEC-RPT-02 (Single-Truth Human Text Renderer)**:
  - `render_text_report(verdicts: list[dict], coverage: dict, exit_code: int, command: str = "check") -> str`:
    - Derive ALL summary counts directly from `verdicts` (single canonical list: `blocking_drift`, `unresolved_blind_spots`, `stale_decisions`, `decided`, `advisory`, `aligned`) so `sum(counts) == len(verdicts)`.
    - Classify each verdict `v` generically (zero `env_var`-specific strings):
      1. `v.get("verdict_kind") in ("stale_decision", "stale_decisions")` -> `stale_decisions`
      2. `v.get("decision") is not None` or `v.get("verdict_kind") == "decided"` -> `decided`
      3. `v.get("verdict_kind") == "aligned"` -> `aligned`
      4. `v.get("verdict_kind") in ("blind_spot", "unresolved_blind_spots")` -> `unresolved_blind_spots`
      5. `v.get("blocking") is True` or `v.get("verdict_kind") == "blocking_drift"` -> `blocking_drift`
      6. Otherwise -> `advisory`
    - Format `Coverage:` line compactly: for any `list` value in `coverage` (such as `scanned`, `excluded_dirs_files`, `unsupported`, `parse_error`, `unreadable`), render `f"{k}={len(v)}"` instead of dumping the raw file list!
    - Render decided verdicts with `[decided]` cleanly without any `[undecided]` prefix.
    - When `command == "inventory"`, NEVER print contradictory `exit 1` / gate-block headers.
    - Return deterministic UTF-8 text ending with `\n`.
