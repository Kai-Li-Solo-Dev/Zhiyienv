# Design: `query_verify_core`

- **Module**: `zhiyienv/core/query_verify_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Imports**: `from __future__ import annotations`, `import fnmatch`, `import re`, `from zhiyienv.core import schema_core`

## Constants

- `_VALID_FILTER_KEYS: frozenset[str] = frozenset({"contract_kind", "boundary", "status", "file", "key"})`
- `_GLOB_FILTER_KEYS: frozenset[str] = frozenset({"file", "key"})`
- `_SEARCH_FIELDS: tuple[str, ...] = ("key", "file", "fact_id", "enclosing_qualname", "detail", "norm_snippet")`
- `_CITATION_RE: re.Pattern[str] = re.compile(r"\[([a-z_]+):([0-9a-f]{12}(?:#[0-9]+)?)\]")`

## Public API & Exact Contracts

### 1. `parse_filters(raw_filters: list[str]) -> list[list[str]]`
- Validates `isinstance(raw_filters, list)`. Raises `ValueError` otherwise.
- For each element at `idx`:
  - Must be `str` containing `"="`. Raises `ValueError` otherwise.
  - Split once on `"="` (`key, val = item.split("=", 1)`).
  - Validate `(key, val)` via `_validate_filter_pair((key, val), idx)` (`key` in `_VALID_FILTER_KEYS`, `val` non-empty `str`).
  - Append `[key, val]` (JSON-compatible 2-element `list[str]`).
- Returns `list[list[str]]`.

### 2. `filter_facts(facts: list[dict], filters: list[list[str] | tuple[str, str]]) -> list[dict]`
- Validates `isinstance(facts, list)` and `isinstance(filters, list)`. Raises `ValueError` otherwise.
- Validates every pair in `filters` via `_validate_filter_pair` (accepts both `list` and `tuple` 2-item pairs; raises `ValueError` on invalid length, key, or empty value).
- Validates every element in `facts` is a `dict`; raises `ValueError` otherwise.
- Applies all `(field, pattern)` predicates with logical AND:
  - If `fact.get(field)` is not a `str`, the predicate evaluates to `False`.
  - For `field in {"file", "key"}`, uses `fnmatch.fnmatchcase(raw, pattern)`.
  - For `field in {"contract_kind", "boundary", "status"}`, uses exact equality `raw == pattern`.
- Preserves original order of matching fact dicts.

### 3. `query_packs(catalog: dict) -> dict`
- Validates `catalog` via `_validate_catalog` (`isinstance(catalog, dict)` and `isinstance(catalog.get("types"), dict)`). Raises `ValueError` otherwise.
- For each `domain_type, entry` in `catalog["types"].items()`:
  - Validates `entry` is a `dict` and `entry.get("facts")` is a `list` (raises `ValueError` otherwise).
  - Emits:
    ```python
    {
        "type": entry.get("type", domain_type),
        "status": entry.get("status"),
        "provider": entry.get("provider"),
        "unchecked": entry.get("unchecked"),
        "pack": entry.get("pack"),
        "fact_count": len(entry["facts"]),
    }
    ```
- Returns `{domain_type: summary_dict, ...}`.

### 4. `query_get(catalog: dict, domain_type: str, filters: list[list[str] | tuple[str, str]] | None = None) -> dict`
- Validates `catalog` via `_validate_catalog`.
- Validates `isinstance(domain_type, str)` and `domain_type in catalog["types"]`; if absent, raises `ValueError` including `sorted(catalog["types"].keys())`.
- Validates `entry = catalog["types"][domain_type]` is a `dict` with `facts` as a `list` (raises `ValueError` otherwise).
- Applies `filter_facts(facts, [] if filters is None else filters)`.
- Returns `{"type": domain_type, "facts": filtered_facts, "total": len(filtered_facts)}`.

### 5. `query_search(catalog: dict, query: str, filters: list[list[str] | tuple[str, str]] | None = None) -> list[dict]`
- Validates `catalog` via `_validate_catalog`.
- Validates `isinstance(query, str) and bool(query.strip())`; raises `ValueError` otherwise.
- Computes `needle = query.lower()`.
- Iterates `catalog["types"].values()` in insertion order; for each `dict` entry with `facts` as a `list`, collects every `dict` fact where any `str` field in `_SEARCH_FIELDS` (`"key"`, `"file"`, `"fact_id"`, `"enclosing_qualname"`, `"detail"`, `"norm_snippet"`) contains `needle` case-insensitively (`needle in val.lower()`).
- Applies `filter_facts(matched, [] if filters is None else filters)` and returns the resulting `list[dict]`.

### 6. `verify_report_citations(catalog: dict, report_text: str) -> dict`
- Validates `catalog` via `_validate_catalog` and `isinstance(report_text, str)`; raises `ValueError` otherwise.
- Builds `{domain_type: set_of_fact_ids}` from `catalog["types"]` (`_build_fact_id_index`).
- Extracts all `(domain_type, fact_id)` matches using `_CITATION_RE.findall(report_text)` in order of appearance.
- Each match becomes `{"token": f"[{domain_type}:{fact_id}]", "type": domain_type, "fact_id": fact_id}`.
  - If `fact_id` is in `index.get(domain_type, set())`, append to `valid`.
  - Otherwise append to `invalid`.
- Sets `ok = len(invalid) == 0` and `exit_code = schema_core.EXIT_OK if ok else schema_core.EXIT_GATE_BLOCK` (`0` or `1`).
- Returns:
  ```python
  {
      "ok": ok,
      "exit_code": exit_code,
      "total_citations": len(valid) + len(invalid),
      "valid": valid,
      "invalid": invalid,
  }
  ```

## Helpers
- `_validate_catalog(catalog: object) -> dict`
- `_validate_filter_pair(item: object, idx: int) -> tuple[str, str]`
- `_matches_filter(fact: dict, field: str, pattern: str) -> bool`
- `_fact_matches_all(fact: dict, pairs: list[tuple[str, str]]) -> bool`
- `_summarize_pack_entry(domain_type: str, entry: object) -> dict`
- `_fact_matches_query(fact: dict, needle: str) -> bool`
- `_build_fact_id_index(types_map: dict) -> dict[str, set[str]]`
