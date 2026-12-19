# Unit Spec: `env_var_rules_core`

- **Module Path**: `zhiyienv/policies/env_var_rules_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-EVR-01 (Default-v1 Taxonomy & Built-in/Infra Tables)**:
  - Export `ENV_VAR_CONTRACT_KIND: str = "env_var"`.
  - Export `ALLOWED_DECISION_STATUSES: frozenset[str] = frozenset({"accepted", "external", "ignored_optional", "assigned_boundary"})`.
  - Export `EXEMPT_BOUNDARIES: frozenset[str] = frozenset({"os_builtin", "external_process", "third_party_service"})`.
  - Export `OS_BUILTIN_EXACT: frozenset[str]` (`PATH`, `HOME`, `USER`, `SHELL`, `TERM`, `TZ`, `PWD`, `TMPDIR`, `TEMP`, `TMP`, `LANG`, `VIRTUAL_ENV`, `NO_COLOR`, `CI`, `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, `http_proxy`, `https_proxy`, `no_proxy`, `PYTHONPATH`, `PYTHONDONTWRITEBYTECODE`, `PYTHONUNBUFFERED`).
  - Export `OS_BUILTIN_PREFIXES: tuple[str, ...] = ("LC_", "XDG_", "UV_", "PIP_", "CARGO_", "RUSTUP_", "NPM_", "NODE_")`.
  - Export `FRONTEND_PREFIXES: tuple[str, ...] = ("VITE_", "NEXT_PUBLIC_", "REACT_APP_", "NUXT_PUBLIC_", "PUBLIC_")`.
  - Export `KNOWN_INFRA_IMAGES: frozenset[str] = frozenset({"postgres", "mysql", "mariadb", "redis", "mongo", "mongodb", "rabbitmq", "kafka", "minio", "elasticsearch", "nginx", "traefik", "caddy", "mailhog", "mailpit", "localstack"})`.

- **SPEC-EVR-02 (Pure Classifiers)**:
  - `is_os_builtin_key(key: str) -> bool`: validate `key` is non-empty `str` (raise `ValueError` otherwise). Return `True` if `key` in `OS_BUILTIN_EXACT` or starts with any prefix in `OS_BUILTIN_PREFIXES`.
  - `classify_key_boundary(key: str, default_boundary: str = "app_runtime") -> str`: validate `key` and `default_boundary` are non-empty `str` (raise `ValueError` otherwise). Return `"os_builtin"` if `is_os_builtin_key(key)`, `"frontend_build"` if `key` starts with any prefix in `FRONTEND_PREFIXES`, else `default_boundary`.
  - `is_known_infra_image(image: str) -> bool`: validate `image` is non-empty `str` (raise `ValueError` otherwise). Extract repo base name (strip registry prefix before last `/`, strip `:tag` and `@digest`, lowercase) and check membership in `KNOWN_INFRA_IMAGES`.
  - `is_dev_override_filename(filename: str) -> bool`: validate `filename` is non-empty `str` (raise `ValueError` otherwise). Lowercase basename; return `True` if it contains `override` or `.dev.` or `.local.` or ends with `.dev.yml`/`.dev.yaml`.

- **SPEC-EVR-03 (Fail-Closed `[contracts.env_var]` Config Validator)**:
  - `validate_env_var_config(raw: dict) -> dict`:
    - Require `isinstance(raw, dict)` (raise `ValueError` otherwise).
    - Allowed keys ONLY: `{"wrapper_calls", "spawn_boundaries", "strict_test_env", "strict_third_party_env"}`. Unknown keys raise `ValueError`.
    - `wrapper_calls` (default `[]`): `list` of non-empty `str`.
    - `strict_test_env` (default `False`): `bool`.
    - `strict_third_party_env` (default `False`): `bool`.
    - `spawn_boundaries` (default `{}`): `dict` mapping non-empty `str` key -> one of: (a) non-empty `str` (path/glob/named boundary), (b) non-empty `list` of non-empty `str`, or (c) `{"external": True}` (exact dict with `external` bool). Any other value raises `ValueError`.
    - Return normalized config dict.
