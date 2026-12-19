# Design: `coverage_gate_core`

- **Module Path**: `zhiyienv/core/coverage_gate_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Imports**: `from __future__ import annotations` and `from zhiyienv.core import schema_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines (~80 lines).

## Constants

- `BUCKET_NAMES: tuple[str, ...] = ("scanned", "excluded_dirs_files", "unsupported", "parse_error", "unreadable")`
- `_NON_EXCLUDED_BUCKETS: tuple[str, ...] = ("scanned", "unsupported", "parse_error", "unreadable")`

## Functions

### Public

- `verify_coverage(coverage: dict) -> dict` (`CC=5`, `nesting=1`, `lines=20`)
  1. Validates `coverage` and extracts `(total, buckets)` via `_validate_and_extract_buckets(coverage)`.
  2. **Self-exclusion gate (`exit 2`)**: Calls `_find_leaked_paths(buckets)`. If non-empty, returns:
     `{"ok": False, "exit_code": schema_core.EXIT_USAGE_ERROR, "error": "own_state_leaked", "leaked_paths": leaked}`
  3. **Disjointness gate (`exit 3`)**: Calls `_find_overlaps(buckets)`. If non-empty, returns:
     `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_bucket_overlap", "overlaps": overlaps}`
  4. **Conservation gate (`exit 3`)**: Computes `actual_sum = sum(len(paths) for paths in buckets.values())`. If `actual_sum != total`, returns:
     `{"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_conservation_mismatch", "expected": total, "actual": actual_sum}`
  5. **Success (`exit 0`)**: Returns:
     `{"ok": True, "exit_code": schema_core.EXIT_OK, "counts": _build_counts(buckets, total)}`

### Helpers

- `_require_non_neg_int(value: object, name: str) -> int` (`CC=4`, `nesting=1`, `lines=4`)
  - Raises `ValueError` if `isinstance(value, bool)` or `not isinstance(value, int)` or `value < 0`.
- `_extract_path(item: object, bucket_name: str, idx: int) -> str` (`CC=4`, `nesting=1`, `lines=6`)
  - Supports `str` items or `dict` items with a `"path"` key. Raises `ValueError` if missing or not a non-empty `str`.
- `_extract_bucket(coverage: dict, name: str) -> list[str]` (`CC=3`, `nesting=1`, `lines=5`)
  - Validates `coverage.get(name)` is a `list` (raising `ValueError` otherwise) and maps each element through `_extract_path`.
- `_validate_and_extract_buckets(coverage: dict) -> tuple[int, dict[str, list[str]]]` (`CC=2`, `nesting=1`, `lines=6`)
  - Validates `isinstance(coverage, dict)` (raising `ValueError` otherwise), validates `total_walked_entries` via `_require_non_neg_int`, and extracts all 5 `BUCKET_NAMES` via `_extract_bucket`.
- `_is_own_state_path(path: str) -> bool` (`CC=3`, `nesting=1`, `lines=5`)
  - Normalizes `\` to `/` and strips a leading `./` prefix, then returns `norm == ".zhiyienv" or norm.startswith(".zhiyienv/")`.
- `_find_leaked_paths(buckets: dict[str, list[str]]) -> list[str]` (`CC=4`, `nesting=2`, `lines=7`)
  - Scans `_NON_EXCLUDED_BUCKETS` (`scanned`, `unsupported`, `parse_error`, `unreadable`) for any path matching `_is_own_state_path`; returns sorted unique leaked paths.
- `_find_overlaps(buckets: dict[str, list[str]]) -> list[str]` (`CC=4`, `nesting=2`, `lines=6`)
  - Tracks the set of bucket names each path appears in across all 5 buckets; returns sorted paths appearing in more than 1 bucket.
- `_build_counts(buckets: dict[str, list[str]], total: int) -> dict[str, int]` (`CC=2`, `nesting=1`, `lines=4`)
  - Returns `{name: len(buckets[name]) for name in BUCKET_NAMES}` plus `"total": total`.
