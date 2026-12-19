# Design: `zhiyienv.core.rules_core`

## Overview
- **Module**: `zhiyienv/core/rules_core.py`
- **Layer**: Layer 0 (Pure Python 3.11+ stdlib, zero I/O, zero `env_var`-specific logic)
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Exported Constants
- `DEFAULT_EXCLUDE_DIRS`: `.git`, `node_modules`, `__pycache__`, `.zhiyienv`, `.venv`, `venv`, `target`, `dist`, `build`, `.pytest_cache`, `.mypy_cache`
- `ALLOWED_CONFIG_KEYS = frozenset({"exclude_dirs", "max_file_bytes", "mode", "contracts", "zhiyienv"})`
- `ALLOWED_ZHIYIENV_KEYS = frozenset({"exclude_dirs", "max_file_bytes", "mode"})`
- `ALLOWED_MODES = frozenset({"service", "cli", "library"})`
- `LEGACY_ROOT_FILES = frozenset({"zhiyienv.decisions.json", ".zhiyienv.json"})`
- `UNSUPPORTED_EXT_RULES`: 15-extension mapping.

## Public Functions
- `is_excluded_dir(name, extra_excludes=()) -> bool`
- `classify_unsupported_path(rel_path) -> str | None`
- `validate_config(raw_config, contract_validators=None) -> dict`:
  - Rejects unknown top-level keys not in `ALLOWED_CONFIG_KEYS` and unknown keys in `[zhiyienv]` not in `ALLOWED_ZHIYIENV_KEYS`.
  - Unions `exclude_dirs` from top-level and `[zhiyienv]`; top-level `max_file_bytes` / `mode` win over `[zhiyienv]`.
  - Validates `mode` (`None` or in `ALLOWED_MODES`).
  - Returns `{"exclude_dirs": sorted_unique, "max_file_bytes": int, "mode": str | None, "contracts": dict}`.
- `is_tool_state_path(rel_path) -> bool`
- `detect_legacy_root_files(root_entries) -> list[str]`
