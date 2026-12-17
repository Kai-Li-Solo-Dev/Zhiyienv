# Design: `domain_types_core`

- **Module Path**: `zhiyienv/core/domain_types_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Imports**: `from __future__ import annotations`, `import json`, `from zhiyienv.core import schema_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## 1. Public API & Contracts

### `build_bounded_list(items: list, limit: int = schema_core.MAX_PACK_LIST_ITEMS) -> dict`
- **Validation**:
  - `items` must satisfy `isinstance(items, list)`; else raise `ValueError("items must be a list")`.
  - `limit` must satisfy `not isinstance(limit, bool) and isinstance(limit, int) and 1 <= limit <= schema_core.MAX_PACK_LIST_ITEMS`; else raise `ValueError(...)`.
- **Behavior**:
  - Returns `{"items": items[:limit], "shown": min(len(items), limit), "total": len(items)}`.

### `compact_pack_to_budget(pack: dict) -> dict`
- **Validation**:
  - `pack` must satisfy `isinstance(pack, dict)`; else raise `ValueError("pack must be a dict")`.
- **Behavior**:
  1. Clone `pack` via `_clone_pack(pack)` (copies top-level dict, top-level lists, and any bounded dict's `"items"` list so input is never mutated).
  2. Cap any top-level `list` or bounded dict `"items"` list to `schema_core.MAX_PACK_LIST_ITEMS` via `_cap_pack_lists(cloned)`, updating `"shown"` on bounded dicts while preserving `"total"`.
  3. While `_pack_bytes(cloned) > schema_core.MAX_PACK_BYTES`:
     - Find the longest shrinkable list via `_find_longest_shrinkable(cloned)` (top-level `list` with `len > 0`, or top-level `dict` with `isinstance(d.get("items"), list)` and `len(d["items"]) > 0`; tie-break deterministically by `sorted(cloned.keys())`).
     - If `None`, raise `ValueError("pack cannot fit within MAX_PACK_BYTES")`.
     - Pop the last element via `_shrink_pack_once(cloned, target)` (updating `"shown"` if bounded dict, never modifying `"total"`).
  4. Validate with `schema_core.validate_pack_budget(cloned)` and return `cloned`.

### `materialize_domain_types(consumers: list[dict], providers: list[dict], blind_spots: list[dict], coverage: dict, provider_name: str = "zhiyienv", unchecked: list[dict] | None = None) -> dict`
- **Validation**:
  - `consumers`, `providers`, `blind_spots` validated via `_require_dict_list(...)`.
  - `coverage` must satisfy `isinstance(coverage, dict)`; else raise `ValueError("coverage must be a dict")`.
  - `provider_name` must satisfy `isinstance(provider_name, str) and bool(provider_name)`; else raise `ValueError("provider_name must be a non-empty str")`.
  - `unchecked_list` is `[]` if `unchecked is None` else `_require_dict_list(unchecked, "unchecked")`.
- **Behavior**:
  - Sort `consumers`, `providers`, `blind_spots` deterministically by `_fact_sort_key(item)` -> `(str(item.get("file", "")), line_int_or_0, str(item.get("fact_id", "")))`.
  - `status = "partial" if unchecked_list else "ok"`.
  - Materialize all 4 `schema_core.DOMAIN_TYPES` envelopes using `schema_core.make_domain_envelope(...)` and return a dict keyed by the 4 `DOMAIN_TYPES`.

## 2. Exact `pack` Dict Keys for All 4 Domain Types

1. **`boundary_consumers`** (`facts = sorted_consumers`):
   - `"total"`: `int` — `len(sorted_consumers)`
   - `"by_boundary"`: `dict[str, int]` — sorted counts of `item.get("boundary", "unknown")`
   - `"by_contract_kind"`: `dict[str, int]` — sorted counts of `item.get("contract_kind", "unknown")`
   - `"preview"`: `dict` from `build_bounded_list(...)` of `{"fact_id": str, "key": str, "boundary": str, "file": str, "line": int}`

2. **`boundary_providers`** (`facts = sorted_providers`):
   - `"total"`: `int` — `len(sorted_providers)`
   - `"by_boundary"`: `dict[str, int]` — sorted counts of `item.get("boundary", "unknown")`
   - `"by_contract_kind"`: `dict[str, int]` — sorted counts of `item.get("contract_kind", "unknown")`
   - `"preview"`: `dict` from `build_bounded_list(...)` of `{"fact_id": str, "key": str, "boundary": str, "file": str, "line": int}`

3. **`boundary_blind_spots`** (`facts = sorted_blind_spots`):
   - `"total"`: `int` — `len(sorted_blind_spots)`
   - `"by_rule_id"`: `dict[str, int]` — sorted counts of `item.get("rule_id", "unknown")`
   - `"by_boundary"`: `dict[str, int]` — sorted counts of `item.get("boundary", "unknown")`
   - `"preview"`: `dict` from `build_bounded_list(...)` of `{"fact_id": str, "rule_id": str, "boundary": str, "file": str, "line": int}`

4. **`boundary_coverage`** (`facts = [dict(coverage)] if coverage else []`):
   - `"total"`: `int` — `coverage.get("total")` if non-bool `int >= 0`, else `len(consumers) + len(providers) + len(blind_spots)`
   - `"consumers_total"`: `int` — `len(sorted_consumers)`
   - `"providers_total"`: `int` — `len(sorted_providers)`
   - `"blind_spots_total"`: `int` — `len(sorted_blind_spots)`
   - `"unchecked_total"`: `int` — `len(unchecked_list)`
   - `"by_boundary"`: `dict[str, int]` — sorted `{str(k): int(v)}` from `coverage["by_boundary"]` if it is a `dict`, else merged boundary counts from `consumers + providers + blind_spots`
   - `"details"`: `dict` — sorted scalar (`str | int | float | bool`) entries from `coverage` excluding `"total"` and `"by_boundary"`

All 4 `pack` dicts are passed through `compact_pack_to_budget(pack)` before `schema_core.make_domain_envelope(...)`.
