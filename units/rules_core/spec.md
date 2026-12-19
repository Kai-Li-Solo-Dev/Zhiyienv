# Unit Spec: `rules_core`

- **Module Path**: `zhiyienv/core/rules_core.py`
- **Layer**: Layer 0 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var`-specific logic)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RUL-01 (Universal Default Exclusions & Unsupported File Patterns)**:
  - Export `DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset({".git", "node_modules", "__pycache__", ".zhiyienv", ".venv", "venv", "target", "dist", "build", ".pytest_cache", ".mypy_cache"})`.
  - Export `UNSUPPORTED_EXT_RULES: dict[str, str]` mapping extensions (`.sh`, `.bash`, `.zsh`, `.go`, `.tf`, `.tfvars`, `.hcl`, `.rb`, `.java`, `.kt`, `.cs`, `.php`, `.c`, `.cpp`, `.h`) to rule IDs (`"unsupported_shell"`, `"unsupported_go"`, `"unsupported_terraform"`, etc.).
  - `is_excluded_dir(name: str, extra_excludes: list[str] | tuple[str, ...] = ()) -> bool`: validate `name` is non-empty `str` (raise `ValueError` otherwise), return `True` if `name` is in `DEFAULT_EXCLUDE_DIRS` or `extra_excludes`.
  - `classify_unsupported_path(rel_path: str) -> str | None`: validate `rel_path` is non-empty `str` (raise `ValueError` otherwise). Return rule ID if extension is in `UNSUPPORTED_EXT_RULES` or path matches `k8s/` / `helm/` YAML manifest patterns; return `None` otherwise.

- **SPEC-RUL-02 (Fail-Closed `zhiyienv.toml` Structural Validation with `[zhiyienv]` Compatibility)**:
  - `validate_config(raw_config: dict, contract_validators: dict | None = None) -> dict`:
    - Require `isinstance(raw_config, dict)` (raise `ValueError` otherwise).
    - Allowed top-level keys ONLY: `{"exclude_dirs", "max_file_bytes", "mode", "contracts", "zhiyienv"}`. Any unknown top-level key raises `ValueError("unknown config key: ...")`.
    - Optional `[zhiyienv]` compatibility table (`raw_config["zhiyienv"]`, must be `dict`): allowed keys ONLY `{"exclude_dirs", "max_file_bytes", "mode"}` (any other key raises `ValueError("unknown config key: ...")`). Its `exclude_dirs` are unioned with top-level `exclude_dirs`; top-level `max_file_bytes` / `mode` take precedence if both are specified.
    - `exclude_dirs` (optional, default `[]`): must be a `list` of non-empty `str`.
    - `max_file_bytes` (optional, default `schema_core.MAX_FILE_BYTES`): must be `int` (not `bool`) in `1 .. 10 * schema_core.MAX_FILE_BYTES`.
    - `mode` (optional, default `None`): if provided, must be in `("service", "cli", "library")`; raise `ValueError` otherwise.
    - `contracts` (optional, default `{}`): must be a `dict` mapping non-empty `contract_kind` string -> `dict`. If `contract_validators` is provided and contains a callable for `contract_kind`, call it to validate/normalize that sub-table; if a `contract_kind` is present in `contracts` and `contract_validators` is provided without a matching validator, raise `ValueError("unknown contract_kind: ...")`.
    - Return normalized config dict `{"exclude_dirs": sorted_unique_list, "max_file_bytes": int, "mode": mode_or_none, "contracts": validated_contracts}`.

- **SPEC-RUL-03 (Self-Exclusion & Legacy Root File Check)**:
  - `is_tool_state_path(rel_path: str) -> bool`: validate `rel_path` is non-empty `str` (raise `ValueError` otherwise). Normalize backslashes to `/`, strip leading `./`. Return `True` if path equals `.zhiyienv` or starts with `.zhiyienv/`.
  - `detect_legacy_root_files(root_entries: list[str]) -> list[str]`: validate `root_entries` is a `list` of `str` (raise `ValueError` otherwise). Return sorted list of any entries matching `{"zhiyienv.decisions.json", ".zhiyienv.json"}`.
