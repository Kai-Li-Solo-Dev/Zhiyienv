# Design: `env_var_policy_core`

- **Module**: `zhiyienv/policies/env_var_policy_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `zhiyienv.core.schema_core`, `zhiyienv.policies.env_var_rules_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Data Contracts

### 1. `filter_ingest_record(record: dict, source_name: str, config: dict | None = None) -> dict | None` (`SPEC-EVP-01`)
- **Validation**:
  - `source_name` must be non-empty `str`; `config` must be `None` or `dict`; `record` must be `dict`.
  - Required 8 fields:
    - `key`: non-empty `str`
    - `op`: in `("get", "getitem", "contains", "pop", "iter")`
    - `had_default`: `bool`
    - `was_set`: `bool`
    - `caller_scope`: in `("app", "third_party_sdk", "test", "stdlib_or_runner")`
    - `caller_file`: `str` (must be non-empty when promoted)
    - `caller_qualname`: `str` (must be non-empty when promoted)
    - `line`: `int >= 0` and not `bool`
- **Scope filtering & `blocking` calculation**:
  - `stdlib_or_runner` -> returns `None`.
  - `third_party_sdk` -> `blocking = bool(was_set or cfg.get("strict_third_party_env", False) is True)`.
  - `test` -> `blocking = bool(cfg.get("strict_test_env", False) is True)`.
  - `app` -> `blocking = not env_var_rules_core.is_os_builtin_key(key)`.
- **Output**:
  - `boundary = env_var_rules_core.classify_key_boundary(key, "app_runtime")`.
  - `fact = schema_core.make_boundary_fact("boundary_consumers", "env_var", key, boundary, f"ingest_{op}", caller_file, caller_qualname, line, f"{op}({key})", origin="ingest", metadata={"op": op, "had_default": had_default, "was_set": was_set, "caller_scope": caller_scope, "source_name": source_name, "blocking": blocking})`.
  - Returns `{"action": "consumer", "fact": fact, "evidence": {"key": key, "op": op, "was_set": was_set, "source_name": source_name, "caller_file": caller_file, "caller_qualname": caller_qualname}}`.

### 2. `attach_runtime_evidence(blind_spots: list[dict], runtime_evidence: list[dict]) -> list[dict]` (`SPEC-EVP-02`)
- Validates both arguments are `list[dict]`.
- For each blind spot `bs`, finds all `ev` in `runtime_evidence` where `(ev.get("caller_file"), ev.get("caller_qualname")) == (bs.get("file"), bs.get("enclosing_qualname"))`.
- Returns a new list of copied blind spot dicts with `"runtime_evidence"` containing existing entries plus matched entries (preserving order, never mutating inputs, never clearing the blind spot).

### 3. `provider_satisfies_consumer(provider: dict, consumer: dict) -> bool` (`SPEC-EVP-02`)
- Validates both arguments are `dict`.
- `"external_process"` providers NEVER satisfy `"app_runtime"` consumers.
- Exact non-empty `boundary` match (`provider["boundary"] == consumer["boundary"]`) returns `True`.
- If `provider["boundary"].startswith("child_process:")`:
  - Extracts `pattern = provider["boundary"][len("child_process:"):]`.
  - Satisfies `consumer` ONLY if `pattern` is non-empty, `consumer["boundary"] == "app_runtime"`, and `consumer["file"]` matches `pattern` via exact equality, directory prefix (`pattern.rstrip("/") + "/"`), or `fnmatch.fnmatchcase`.

### 4. `classify_env_verdicts(consumers: list[dict], providers: list[dict], blind_spots: list[dict], mode: str = "service", config: dict | None = None) -> list[dict]` (`SPEC-EVP-03`)
- Validates `mode in ("service", "cli", "library")`, `consumers`/`providers`/`blind_spots` are `list[dict]`, and `config` is `None` or `dict`.
- Exempts consumers/providers whose `boundary in env_var_rules_core.EXEMPT_BOUNDARIES` or whose `key` satisfies `env_var_rules_core.is_os_builtin_key(key)`.
- **Consumer evaluation**:
  - Finds matching providers via `key` equality and `provider_satisfies_consumer(provider, consumer)`.
  - If none found: emits `missing_declaration` (`confirmed_by="rule"`, `envelope_status="open"`).
    - `blocking` is `False` in `"library"` mode or if `metadata.get("blocking") is False`.
    - In `"service"` mode, `blocking` is `True` (both required reads and optional reads with defaults block unless declared).
    - In `"cli"` mode, `blocking` is `True` iff `metadata.get("had_default") is False` (required reads block; optional reads with defaults are advisory).
  - If matched: checks for conflicting non-`None` literal defaults (`consumer.metadata.get("default")` vs `provider.metadata.get("default")`):
    - Conflict -> `default_conflict` (`blocking=True`, `confirmed_by="rule"`, `envelope_status="open"`).
    - Otherwise -> `aligned` (`blocking=False`, `confirmed_by="rule"`, `envelope_status="confirmed"`).
- **Provider evaluation (`HD-ENV-4`)**:
  - For each non-exempt provider with no matching non-exempt consumer:
    - Finds all `blind_spots` in the same boundary (`bs.get("boundary") == provider.get("boundary")`) or `"app_runtime"` scope (`bs.get("boundary") == "app_runtime"`), **regardless of whether `bs.get("runtime_evidence")` is empty or non-empty** (`HD-ENV-4`: runtime evidence attaches as context only and NEVER auto-clears a blind spot).
    - If any exist: emits `unused_declaration` with `blocking=False`, `confirmed_by="unchecked"`, `envelope_status="needs-info"`, citing `f"blind_spot:{bs['fact_id']}"` in `evidence`.
    - Otherwise: emits `unused_declaration` with `blocking=(mode != "library")`, `confirmed_by="rule"`, `envelope_status="open"`.
