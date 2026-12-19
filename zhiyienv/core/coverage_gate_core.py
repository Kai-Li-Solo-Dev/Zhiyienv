from __future__ import annotations

from zhiyienv.core import schema_core

BUCKET_NAMES: tuple[str, ...] = (
    "scanned",
    "excluded_dirs_files",
    "unsupported",
    "parse_error",
    "unreadable",
)
_NON_EXCLUDED_BUCKETS: tuple[str, ...] = (
    "scanned",
    "unsupported",
    "parse_error",
    "unreadable",
)


def _require_non_neg_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative int")
    return value


def _extract_path(item: object, bucket_name: str, idx: int) -> str:
    raw = item.get("path") if isinstance(item, dict) else item
    if not isinstance(raw, str) or not raw:
        raise ValueError(f"{bucket_name}[{idx}] must be a non-empty path str")
    return raw


def _extract_bucket(coverage: dict, name: str) -> list[str]:
    raw = coverage.get(name)
    if not isinstance(raw, list):
        raise ValueError(f"coverage[{name!r}] must be a list")
    return [_extract_path(item, name, idx) for idx, item in enumerate(raw)]


def _validate_and_extract_buckets(
    coverage: dict,
) -> tuple[int, dict[str, list[str]]]:
    if not isinstance(coverage, dict):
        raise ValueError("coverage must be a dict")
    total = _require_non_neg_int(
        coverage.get("total_walked_entries"), "total_walked_entries"
    )
    buckets = {name: _extract_bucket(coverage, name) for name in BUCKET_NAMES}
    return total, buckets


def _is_own_state_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    return norm == ".zhiyienv" or norm.startswith(".zhiyienv/")


def _find_leaked_paths(buckets: dict[str, list[str]]) -> list[str]:
    leaked: set[str] = set()
    for name in _NON_EXCLUDED_BUCKETS:
        for path in buckets[name]:
            if _is_own_state_path(path):
                leaked.add(path)
    return sorted(leaked)


def _find_overlaps(buckets: dict[str, list[str]]) -> list[str]:
    seen: dict[str, set[str]] = {}
    for name in BUCKET_NAMES:
        for path in buckets[name]:
            seen.setdefault(path, set()).add(name)
    return sorted(p for p, names in seen.items() if len(names) > 1)


def _build_counts(buckets: dict[str, list[str]], total: int) -> dict[str, int]:
    counts = {name: len(buckets[name]) for name in BUCKET_NAMES}
    counts["total"] = total
    return counts


def verify_coverage(coverage: dict) -> dict:
    total, buckets = _validate_and_extract_buckets(coverage)
    leaked = _find_leaked_paths(buckets)
    if leaked:
        return {"ok": False, "exit_code": schema_core.EXIT_USAGE_ERROR, "error": "own_state_leaked", "leaked_paths": leaked}
    overlaps = _find_overlaps(buckets)
    if overlaps:
        return {"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_bucket_overlap", "overlaps": overlaps}
    actual_sum = sum(len(paths) for paths in buckets.values())
    if actual_sum != total:
        return {"ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR, "error": "coverage_conservation_mismatch", "expected": total, "actual": actual_sum}
    return {"ok": True, "exit_code": schema_core.EXIT_OK, "counts": _build_counts(buckets, total)}
