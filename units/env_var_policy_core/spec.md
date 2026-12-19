# Unit Spec: `env_var_policy_core`

- **Module Path**: `zhiyienv/policies/env_var_policy_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`, `env_var_rules_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-EVP-01 (8-Field Runtime `ingest` Record Filter — `HD-ENV-4`)**:
  - `filter_ingest_record(record: dict, source_name: str, config: dict | None = None) -> dict | None`:
    - Validate `record` is a `dict` containing all 8 required fields: non-empty `key` (`str`), `op` in `("get", "getitem", "contains", "pop", "iter")`, `had_default` (`bool`), `was_set` (`bool`), `caller_scope` in `("app", "third_party_sdk", "test", "stdlib_or_runner")`, `caller_file` (`str`), `caller_qualname` (`str`), `line` (`int >= 0`, not `bool`). Raise `ValueError` on missing/invalid fields.
    - If `caller_scope == "stdlib_or_runner"`, return `None` (dropped before promotion).
    - Determine `blocking` for `third_party_sdk` (`True` ONLY if `was_set is True` or `config.get("strict_third_party_env", False) is True`), `test` (`True` ONLY if `config.get("strict_test_env", False) is True`), `app` (`not env_var_rules_core.is_os_builtin_key(key)`).
    - Return `{"action": "consumer", "fact": schema_core.make_boundary_fact(...), "evidence": {"key": key, "op": op, "was_set": was_set, "source_name": source_name, "caller_file": caller_file, "caller_qualname": caller_qualname}}`.

- **SPEC-EVP-02 (Runtime Evidence Attachment & `child_process` Boundary Matching)**:
  - `attach_runtime_evidence(blind_spots: list[dict], runtime_evidence: list[dict]) -> list[dict]`:
    - For each blind spot, find all runtime evidence entries whose `(caller_file, caller_qualname)` equals `(blind_spot["file"], blind_spot["enclosing_qualname"])` and attach them (without mutating input dicts and without auto-clearing the blind spot).
  - `provider_satisfies_consumer(provider: dict, consumer: dict) -> bool`:
    - Exact boundary match satisfies (`provider["boundary"] == consumer["boundary"]`).
    - `HD-ENV-2`: If `provider["boundary"].startswith("child_process:")`, extract `<pattern>` after `"child_process:"`; satisfy `consumer` ONLY if `consumer["boundary"] == "app_runtime"` AND `consumer["file"]` matches `<pattern>` (exact, prefix directory `<pattern>/`, or `fnmatchcase` glob). Never satisfy unrelated `app_runtime` consumers.
    - `"external_process"` providers NEVER satisfy `app_runtime` consumers.

- **SPEC-EVP-03 (Mode Semantics & Blind-Spot-Safe Reconciliation)**:
  - `classify_env_verdicts(consumers: list[dict], providers: list[dict], blind_spots: list[dict], mode: str = "service", config: dict | None = None) -> list[dict]`:
    - Validate `mode in ("service", "cli", "library")` (raise `ValueError` otherwise).
    - Exempt `os_builtin` / `external_process` / `third_party_service` as appropriate.
    - For consumers without a matching provider (`missing_declaration`):
      - If `metadata.get("blocking") is False` -> advisory (`blocking=False`).
      - `library`: ALWAYS advisory (`blocking=False`).
      - `service`: ALWAYS blocking (`blocking=True`), including optional reads with defaults (`had_default is True`) as well as required reads (`had_default is False`).
      - `cli`: required reads (`had_default is False`) are blocking (`blocking=True`); optional reads with defaults (`had_default is True`) are advisory (`blocking=False`).
    - For providers without a matching consumer: emit `unused_declaration` — **downgraded to advisory (`blocking=False`)** whenever ANY `blind_spot` exists in the same boundary (or `app_runtime` scope), **regardless of whether `runtime_evidence` is attached** (`HD-ENV-4`: runtime evidence attaches as context only and NEVER auto-clears a blind spot), citing the blind spot `fact_id`(s).
    - For matching consumer + provider with conflicting literal defaults -> blocking `default_conflict`.
    - For matching consumer + provider with no conflict -> `aligned` (`blocking=False`).
    - Return canonical list of `schema_core.make_verdict(...)` dicts.
