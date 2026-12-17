# Unit Spec: `query_verify_core`

- **Module Path**: `zhiyienv/core/query_verify_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-QRY-01 (Repeatable `--filter key=value` Parser & Matcher)**:
  - `parse_filters(raw_filters: list[str]) -> list[tuple[str, str]]`:
    - Validate `isinstance(raw_filters, list)` of `str`.
    - Each item MUST have `key=value` where `key` in `{"contract_kind", "boundary", "status", "file", "key"}` and `value` is non-empty; raise `ValueError` otherwise.
  - `filter_facts(facts: list[dict], filters: list[tuple[str, str]]) -> list[dict]`:
    - Apply all `(field, pattern)` predicates with logical AND: exact match for `contract_kind`, `boundary`, `status`; `fnmatch.fnmatchcase` glob match for `file` and `key`.

- **SPEC-QRY-02 (Two-Level Catalog Query: `packs`, `get`, `search`)**:
  - `query_packs(catalog: dict) -> dict`:
    - Return `{t: {"type": e["type"], "status": e["status"], "provider": e["provider"], "unchecked": e["unchecked"], "pack": e["pack"], "fact_count": len(e["facts"])}}` for every registered domain type in `catalog["types"]`. Raise `ValueError` if `catalog` lacks `"types"` dict.
  - `query_get(catalog: dict, domain_type: str, filters: list[tuple[str, str]] | None = None) -> dict`:
    - Validate `domain_type` exists in `catalog["types"]` (raise `ValueError` with known types if absent).
    - Return `{"type": domain_type, "facts": filtered_facts, "total": len(filtered_facts)}`.
  - `query_search(catalog: dict, query: str, filters: list[tuple[str, str]] | None = None) -> list[dict]`:
    - Validate non-empty `query` (`str`). Case-insensitive substring search across `key`, `file`, `fact_id`, `enclosing_qualname`, `detail`, `norm_snippet` across all types in `catalog["types"]`, then apply `filters`.

- **SPEC-QRY-03 (Format-Agnostic `[type:fact_id]` Citation Verifier)**:
  - `verify_report_citations(catalog: dict, report_text: str) -> dict`:
    - Validate `isinstance(report_text, str)` and valid `catalog["types"]`.
    - Extract all `[<type>:<fact_id>]` tokens matching `r"\[([a-z_]+):([0-9a-f]{12}(?:#[0-9]+)?)\]"`.
    - Check each citation against `catalog["types"][<type>]["facts"]` `fact_id` set.
    - Return `{"ok": len(invalid) == 0, "exit_code": 0 if ok else 1, "total_citations": ..., "valid": [...], "invalid": [...]}`.
