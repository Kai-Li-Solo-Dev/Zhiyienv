# Unit Spec: `rules_core`

- **Module Path**: `zhiyienv/core/rules_core.py`
- **Layer**: Layer 0 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RUL-01 (Exclusions, Unsupported Patterns, Legacy Files & Env Key Rules)**:
  - `DEFAULT_EXCLUDE_DIRS`: `.git`, `node_modules`, `__pycache__`, `.zhiyienv`, `.venv`, `venv`, `target`, `dist`, `build`, `.pytest_cache`, `.mypy_cache`.
  - `ALLOWED_DECISION_STATUSES = frozenset({"accepted", "external", "ignored_optional", "assigned_boundary"})`.
  - `ALLOWED_MODES = frozenset({"service", "cli"})`.
  - `KNOWN_EXTERNAL_BINARIES`: `frozenset({"gh", "git", "curl", "wget", "docker", "bwrap", "pip", "uv", "npm", "npx", "yarn", "pnpm", "cargo", "rustc", "go", "make", "cmake", "ssh", "scp", "rsync", "aws", "gcloud", "kubectl", "helm", "terraform", "sqlite3", "psql"})`.
  - `is_excluded_dir(name: str, extra_excludes: list[str] | tuple[str, ...] = ()) -> bool`
  - `classify_unsupported_path(rel_path: str) -> str | None`
  - `detect_legacy_root_files(root_entries: list[str]) -> list[str]`
  - `is_os_builtin_key(key: str) -> bool`: PATH, HOME, USER, SHELL, TERM, TZ, PWD, LANG, LC_*, XDG_*, NO_COLOR, FORCE_COLOR, CI, GITHUB_*, RUNNER_*, VIRTUAL_ENV, PYTHONPATH, PYTHONUNBUFFERED, HTTP_PROXY, HTTPS_PROXY, NO_PROXY, TMPDIR, TEMP, TMP, CARGO_*, RUSTUP_*.
  - `is_frontend_build_key(key: str) -> bool`: prefixes `NEXT_PUBLIC_`, `VITE_`, `REACT_APP_`, `NUXT_PUBLIC_`, `PUBLIC_`.
  - `is_known_infra_image(image: str) -> bool`: postgres, redis, mysql, mariadb, mongo, nginx, rabbitmq, kafka, minio, elasticsearch, mailhog, localstack.
- **SPEC-RUL-02 (Fail-Closed `zhiyienv.toml` Validator with `[zhiyienv]` Compatibility)**:
  - `validate_config(raw_config: dict) -> dict`:
    - Allowed top-level keys: `{"exclude_dirs", "max_file_bytes", "mode", "wrapper_calls", "spawn_boundaries", "strict_test_env", "strict_third_party_env", "zhiyienv"}` (plus optional `"contracts"` with `"env_var"` sub-table for v1 compatibility). Unknown keys raise `ValueError("unknown config key: ...")`.
    - Optional `[zhiyienv]` section supports `exclude_dirs`, `max_file_bytes`, `mode`.
    - Return normalized dict `{"exclude_dirs": list[str], "max_file_bytes": int, "mode": str | None, "wrapper_calls": list[str], "spawn_boundaries": dict[str, str], "strict_test_env": bool, "strict_third_party_env": bool}`.
