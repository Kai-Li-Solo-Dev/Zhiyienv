# Unit Design: `rules_core`

- **Module Path**: `zhiyienv/core/rules_core.py`
- **Layer**: Layer 0 (Zero I/O, Pure Python 3.11+ stdlib only)
- **Dependencies**: `zhiyienv.core.schema_core` (`MAX_FILE_BYTES`)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Constants (`SPEC-RUL-01`)
- `DEFAULT_EXCLUDE_DIRS`: `frozenset({".git", "node_modules", "__pycache__", ".zhiyienv", ".venv", "venv", "target", "dist", "build", ".pytest_cache", ".mypy_cache"})`
- `ALLOWED_DECISION_STATUSES`: `frozenset({"accepted", "external", "ignored_optional", "assigned_boundary"})`
- `ALLOWED_MODES`: `frozenset({"service", "cli"})`
- `KNOWN_EXTERNAL_BINARIES`: `frozenset({"gh", "git", "curl", "wget", "docker", "bwrap", "pip", "uv", "npm", "npx", "yarn", "pnpm", "cargo", "rustc", "go", "make", "cmake", "ssh", "scp", "rsync", "aws", "gcloud", "kubectl", "helm", "terraform", "sqlite3", "psql"})`
- `LEGACY_ROOT_FILES`: `frozenset({"zhiyienv.decisions.json", ".zhiyienv.json"})`
- `OS_BUILTIN_EXACT_KEYS`: `frozenset({"PATH", "HOME", "USER", "SHELL", "TERM", "TZ", "PWD", "LANG", "NO_COLOR", "FORCE_COLOR", "CI", "VIRTUAL_ENV", "PYTHONPATH", "PYTHONUNBUFFERED", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "TMPDIR", "TEMP", "TMP"})`
- `OS_BUILTIN_PREFIXES`: `("LC_", "XDG_", "GITHUB_", "RUNNER_", "CARGO_", "RUSTUP_")`
- `FRONTEND_BUILD_PREFIXES`: `("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "NUXT_PUBLIC_", "PUBLIC_")`
- `KNOWN_INFRA_IMAGES`: `frozenset({"postgres", "redis", "mysql", "mariadb", "mongo", "nginx", "rabbitmq", "kafka", "minio", "elasticsearch", "mailhog", "localstack"})`
- `SUPPORTED_CODE_EXTS`, `COMPOSE_FILENAMES`, `UNSUPPORTED_EXT_RULES`, `UNSUPPORTED_FILENAMES`.

## Functions
- `is_excluded_dir(name: str, extra_excludes: list[str] | tuple[str, ...] = ()) -> bool`
- `classify_unsupported_path(rel_path: str) -> str | None`: returns `None` for supported files (`.py`/`.js`/`.mjs`/`.cjs`/`.ts`/`.mts`/`.cts`/`.jsx`/`.tsx`/`.rs`, `.env`/`.env.*`, `Dockerfile`/`Dockerfile.*`/`*.dockerfile`, `COMPOSE_FILENAMES`, `.github/workflows/*.yml`/`.yaml`), else reason from `UNSUPPORTED_FILENAMES` or `UNSUPPORTED_EXT_RULES`, else `None`.
- `detect_legacy_root_files(root_entries: list[str]) -> list[str]`: returns sorted matches in `LEGACY_ROOT_FILES`.
- `is_os_builtin_key(key: str) -> bool`
- `is_frontend_build_key(key: str) -> bool`
- `is_known_infra_image(image: str) -> bool`: strips `@digest`, takes last `/` segment, strips `:tag`, lowercases, checks `KNOWN_INFRA_IMAGES`.
- `validate_config(raw_config: dict) -> dict` (`SPEC-RUL-02`): fail-closed on unknown keys at top-level, `[zhiyienv]`, `[contracts]`, `[contracts.env_var]`; precedence `top-level > [zhiyienv] > [contracts.env_var] > defaults`; rejects `bool` for `max_file_bytes` and rejects unknown `mode` values.
