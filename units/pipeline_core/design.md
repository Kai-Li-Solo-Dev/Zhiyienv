# Design: `pipeline_core`

- **Module**: `zhiyienv/core/pipeline_core.py`
- **Layer**: Layer 2 (Pure Python 3.11+ stdlib, Zero I/O, Zero `env_var`-specific logic, Zero Layer 1 imports)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Key Update
- `_build_unchecked_scope(merged_unchecked: list[dict], cov: dict) -> list[dict[str, str]]`:
  - Emits `{"item": label, "reason": reason}` for each item in `merged_unchecked` (defaulting `reason` to `"unchecked"` if empty/missing).
  - For coverage buckets `("unsupported", "parse_error", "unreadable")` ONLY (never dumping `excluded_dirs_files` into `unchecked_scope`), emits `{"item": path_str, "reason": reason_str}`, handling both `str` entries (`item=entry, reason=bucket`) and `dict` entries (`item=entry["path"], reason=entry.get("reason") or entry.get("rule") or bucket`).
