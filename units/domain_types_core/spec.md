# Unit Spec: `domain_types_core`

- **Module Path**: `zhiyienv/core/domain_types_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var` logic, Zero Layer 1 imports)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-DOM-01 (Bounded Pack Builder)**:
  - `build_bounded_list(items: list, limit: int = schema_core.MAX_PACK_LIST_ITEMS) -> dict`:
    - Validate `isinstance(items, list)` and `isinstance(limit, int)` (not `bool`) in `1..schema_core.MAX_PACK_LIST_ITEMS`.
    - Return `{"items": items[:limit], "shown": min(len(items), limit), "total": len(items)}`.
  - `compact_pack_to_budget(pack: dict) -> dict`:
    - Validate `isinstance(pack, dict)`. Enforce `schema_core.validate_pack_budget(pack)` — if already within `MAX_PACK_BYTES` and `MAX_PACK_LIST_ITEMS`, return a copy.
    - If serialized bytes exceed `MAX_PACK_BYTES`, shrink top-level list fields (`items` inside bounded dicts or top-level lists) deterministically from the end while preserving `total` counts until `<= MAX_PACK_BYTES`; raise `ValueError` if even empty lists cannot fit within `MAX_PACK_BYTES`.

- **SPEC-DOM-02 (Four Domain Type Materializers)**:
  - `materialize_domain_types(consumers: list[dict], providers: list[dict], blind_spots: list[dict], coverage: dict, provider_name: str = "zhiyienv", unchecked: list[dict] | None = None) -> dict`:
    - Validate all inputs (`consumers`, `providers`, `blind_spots` are lists of dicts; `coverage` is dict; `provider_name` is non-empty `str`).
    - Sort `consumers`, `providers`, `blind_spots` deterministically by `(file, line, fact_id)`.
    - Materialize all 4 `schema_core.DOMAIN_TYPES` envelopes (`boundary_consumers`, `boundary_providers`, `boundary_blind_spots`, `boundary_coverage`) via `schema_core.make_domain_envelope(...)`.
    - Every Domain Type key MUST always be present even when `facts == []`.
    - Each `pack` includes exact totals (`total`), grouped counts (e.g. by `boundary` or `rule_id`), and bounded preview lists (`K <= 10`) fitting strictly within `<= 4096` bytes.
    - Return dict keyed by the 4 `DOMAIN_TYPES`.
