# Unit Spec: `coverage_gate_core`

- **Module Path**: `zhiyienv/core/coverage_gate_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-COV-01 (Closed 5-Bucket Conservation & Disjointness Gate)**:
  - `verify_coverage(coverage: dict) -> dict`:
    - Require `isinstance(coverage, dict)` containing `total_walked_entries` (`int >= 0`, not `bool`) and 5 list buckets: `scanned`, `excluded_dirs_files`, `unsupported`, `parse_error`, `unreadable`. Raise `ValueError` on missing/wrong-type fields.
    - Extract entry path strings from each bucket (supporting either `str` items or dicts with `"path"` key).
    - **Self-exclusion gate (`exit 2`)**: if any entry in `scanned`, `unsupported`, `parse_error`, or `unreadable` starts with `.zhiyienv/` or equals `.zhiyienv`, return `{"ok": False, "exit_code": schema_core.EXIT_USAGE_ERROR, "error": "own_state_leaked", "leaked_paths": [...]}`.
    - **Disjointness gate (`exit 3`)**: if any path appears in more than one of the 5 buckets (e.g. a `parse_error` file also appearing in `scanned`), return `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_bucket_overlap", "overlaps": [...]}`.
    - **Conservation gate (`exit 3`)**: if `sum(len(bucket) for bucket in 5 buckets) != total_walked_entries`, return `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_conservation_mismatch", "expected": total_walked_entries, "actual": actual_sum}`.
    - Otherwise return `{"ok": True, "exit_code": schema_core.EXIT_OK, "counts": {"scanned": ..., "excluded_dirs_files": ..., "unsupported": ..., "parse_error": ..., "unreadable": ..., "total": total_walked_entries}}`.
