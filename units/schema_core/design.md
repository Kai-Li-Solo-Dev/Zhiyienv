# Design: `schema_core` (`zhiyienv/core/schema_core.py`)

## 1. Overview & Constraints
- **Layer**: Layer 0 (Pure Python 3.11+ stdlib only: `hashlib`, `json`, `re`; zero I/O, zero `env_var`-specific logic).
- **Complexity Budget**: Every function strictly satisfies `CC <= 6`, `nesting <= 3`, `lines <= 25`; total module `<= 350` lines.

## 2. Module-Level Constants (`SPEC-SCH-01`)
- `SCHEMA_VERSION: str = "1.0.0"`, `ENVELOPE_SOURCE: str = "zhiyienv"`
- `MAX_WALKED_ENTRIES: int = 10_000`, `MAX_FILE_BYTES: int = 2 * 1024 * 1024`, `MAX_PACK_BYTES: int = 4096`, `MAX_PACK_LIST_ITEMS: int = 10`
- `DOMAIN_TYPES = ("boundary_consumers", "boundary_providers", "boundary_blind_spots", "boundary_coverage")`
- `FACT_ENVELOPE_STATUSES = frozenset({"open", "confirmed", "rejected", "needs-info"})`
- `EXIT_OK = 0`, `EXIT_GATE_BLOCK = 1`, `EXIT_USAGE_ERROR = 2`, `EXIT_SYSTEM_ERROR = 3`

## 3. Private Helper Decomposition
1. `_require_non_empty_str(value: object, name: str) -> str`
2. `_require_non_neg_int(value: object, name: str) -> int`
3. `_require_str_list(value: object, name: str) -> list[str]`
4. `_require_dict_list(value: object, name: str) -> list[dict]`
5. `_require_in_set(value: object, valid: frozenset[str] | tuple[str, ...], name: str) -> str`
6. `_copy_optional_dict(value: object, name: str) -> dict`
7. `_validate_finding(finding: object, idx: int) -> dict`:
   - Validates `finding` is a `dict` with non-empty `logical_id`, `summary`, `dict` `evidence` (NOT a `list`; raises `ValueError` otherwise), `confirmed_by` in `{"rule", "unchecked"}`, and `status` in `FACT_ENVELOPE_STATUSES`.
8. `_validate_unchecked_scope(value: object) -> list[dict[str, str]]`:
   - Validates `value` is a `list` of `dict` where every entry has non-empty `str` `"item"` and non-empty `str` `"reason"` (raises `ValueError` on bare strings or missing keys). Returns copied `{"item": ..., "reason": ...}` dicts.

## 4. Public API Signatures & Behavior
- `normalize_snippet`, `compute_fact_id`, `compute_expr_hash`, `compute_decision_fp` (`SPEC-SCH-02`)
- `make_boundary_fact`, `make_blind_spot`, `make_decision`, `make_verdict` (`SPEC-SCH-03`)
- `validate_pack_budget`, `make_domain_envelope`, `make_fact_envelope` (`SPEC-SCH-04`):
  - `make_fact_envelope` validates `checked_scope` as non-empty `str` list, `unchecked_scope` via `_validate_unchecked_scope`, and `findings` via `_validate_finding` (requiring `evidence` as `dict`).
