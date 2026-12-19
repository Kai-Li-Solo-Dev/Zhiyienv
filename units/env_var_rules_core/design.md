# Design: `env_var_rules_core`

- **Target Module**: `zhiyienv/policies/env_var_rules_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `zhiyienv.core.schema_core` (taxonomy/contract alignment; zero runtime I/O)
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; total module `<= 350` lines.

## 1. Module Constants (`SPEC-EVR-01`)

```python
from __future__ import annotations

ENV_VAR_CONTRACT_KIND: str = "env_var"

ALLOWED_DECISION_STATUSES: frozenset[str] = frozenset({
    "accepted",
    "external",
    "ignored_optional",
    "assigned_boundary",
})

EXEMPT_BOUNDARIES: frozenset[str] = frozenset({
    "os_builtin",
    "external_process",
    "third_party_service",
})

OS_BUILTIN_EXACT: frozenset[str] = frozenset({
    "PATH", "HOME", "USER", "SHELL", "TERM", "TZ", "PWD",
    "TMPDIR", "TEMP", "TMP", "LANG", "VIRTUAL_ENV", "NO_COLOR", "CI",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "no_proxy",
    "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED",
})

OS_BUILTIN_PREFIXES: tuple[str, ...] = (
    "LC_", "XDG_", "UV_", "PIP_", "CARGO_", "RUSTUP_", "NPM_", "NODE_",
)

FRONTEND_PREFIXES: tuple[str, ...] = (
    "VITE_", "NEXT_PUBLIC_", "REACT_APP_", "NUXT_PUBLIC_", "PUBLIC_",
)

KNOWN_INFRA_IMAGES: frozenset[str] = frozenset({
    "postgres", "mysql", "mariadb", "redis", "mongo", "mongodb",
    "rabbitmq", "kafka", "minio", "elasticsearch",
    "nginx", "traefik", "caddy", "mailhog", "mailpit", "localstack",
})

_ALLOWED_CONFIG_KEYS: frozenset[str] = frozenset({
    "wrapper_calls",
    "spawn_boundaries",
    "strict_test_env",
    "strict_third_party_env",
})
```

## 2. Internal Validation Helpers

1. `_require_non_empty_str(value: object, name: str) -> str` (`CC=2, nesting=1, lines=4`)
   - Raises `ValueError(f"{name} must be a non-empty str")` if `not isinstance(value, str) or not value`.
   - Returns `value`.

2. `_require_bool(value: object, name: str) -> bool` (`CC=2, nesting=1, lines=4`)
   - Raises `ValueError(f"{name} must be a bool")` if `not isinstance(value, bool)`.
   - Returns `value`.

3. `_validate_non_empty_str_list(value: object, name: str, allow_empty: bool) -> list[str]` (`CC=4, nesting=1, lines=8`)
   - Raises `ValueError` if `not isinstance(value, list)`.
   - If `not allow_empty and not value`, raises `ValueError(f"{name} must be a non-empty list")`.
   - Iterates `enumerate(value)` and validates each element with `_require_non_empty_str(item, f"{name}[{idx}]")`.
   - Returns a shallow copy `list(value)`.

4. `_validate_spawn_boundary_value(value: object, key: str) -> str | list[str] | dict[str, bool]` (`CC=5, nesting=1, lines=8`)
   - If `isinstance(value, str)`: returns `_require_non_empty_str(value, f"spawn_boundaries[{key!r}]")`.
   - If `isinstance(value, list)`: returns `_validate_non_empty_str_list(value, f"spawn_boundaries[{key!r}]", allow_empty=False)`.
   - If `isinstance(value, dict)` and `set(value.keys()) == {"external"}` and `isinstance(value["external"], bool)`: returns `{"external": value["external"]}`.
   - Otherwise raises `ValueError(f"spawn_boundaries[{key!r}] has invalid boundary value")`.

5. `_validate_spawn_boundaries(raw_boundaries: object) -> dict[str, str | list[str] | dict[str, bool]]` (`CC=3, nesting=1, lines=7`)
   - Raises `ValueError("spawn_boundaries must be a dict")` if `not isinstance(raw_boundaries, dict)`.
   - Validates each `(k, v)` with `_require_non_empty_str(k, "spawn_boundaries key")` and `_validate_spawn_boundary_value(v, k)`.
   - Returns normalized `dict`.

## 3. Public Functions (`SPEC-EVR-02`, `SPEC-EVR-03`)

1. `is_os_builtin_key(key: str) -> bool` (`CC=2, nesting=0, lines=4`)
   - Validates `key` via `_require_non_empty_str(key, "key")`.
   - Returns `key in OS_BUILTIN_EXACT or key.startswith(OS_BUILTIN_PREFIXES)`.

2. `classify_key_boundary(key: str, default_boundary: str = "app_runtime") -> str` (`CC=3, nesting=1, lines=8`)
   - Validates `key` and `default_boundary` via `_require_non_empty_str`.
   - Returns `"os_builtin"` if `is_os_builtin_key(key)`.
   - Returns `"frontend_build"` if `key.startswith(FRONTEND_PREFIXES)`.
   - Otherwise returns `default_boundary`.

3. `is_known_infra_image(image: str) -> bool` (`CC=1, nesting=0, lines=6`)
   - Validates `image` via `_require_non_empty_str(image, "image")`.
   - Strips registry prefix before last `/` (`image.rsplit("/", 1)[-1]`), strips `@digest` (`split("@", 1)[0]`), strips `:tag` (`split(":", 1)[0]`), lowercases, and checks membership in `KNOWN_INFRA_IMAGES`.
   - Note: stripping `/` before `:` preserves registry ports such as `localhost:5000/postgres:16`.

4. `is_dev_override_filename(filename: str) -> bool` (`CC=4, nesting=1, lines=6`)
   - Validates `filename` via `_require_non_empty_str(filename, "filename")`.
   - Extracts basename via `filename.replace("\\", "/").rsplit("/", 1)[-1].lower()`.
   - Returns `True` if `"override" in base`, `".dev." in base`, `".local." in base`, or `base.endswith((".dev.yml", ".dev.yaml"))`.

5. `validate_env_var_config(raw: dict) -> dict` (`CC=3, nesting=1, lines=13`)
   - Validates `isinstance(raw, dict)` (raises `ValueError` otherwise).
   - Computes `unknown = set(raw.keys()) - _ALLOWED_CONFIG_KEYS`; raises `ValueError` if non-empty (fail-closed).
   - Normalizes:
     - `"wrapper_calls"`: `_validate_non_empty_str_list(raw.get("wrapper_calls", []), "wrapper_calls", allow_empty=True)`
     - `"spawn_boundaries"`: `_validate_spawn_boundaries(raw.get("spawn_boundaries", {}))`
     - `"strict_test_env"`: `_require_bool(raw.get("strict_test_env", False), "strict_test_env")`
     - `"strict_third_party_env"`: `_require_bool(raw.get("strict_third_party_env", False), "strict_third_party_env")`
   - Returns normalized `dict`.
