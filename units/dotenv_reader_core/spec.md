# Unit Spec: `dotenv_reader_core`

- **Module Path**: `zhiyienv/readers/dotenv_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-ENV-01 (Quote-Aware `.env*` Line Parser)**:
  - `split_dotenv_value(raw_value: str) -> str`: validate `isinstance(raw_value, str)` (raise `ValueError` otherwise). Strip outer whitespace; if single- or double-quoted, return inner value respecting escaped quotes; if unquoted, strip trailing inline `# comment` (preceded by whitespace) and trim.
  - `extract_substitutions(value: str) -> list[dict]`: validate `isinstance(value, str)` (raise `ValueError` otherwise). Extract `${VAR}`, `${VAR:-default}`, `${VAR-default}`, `${VAR:?err}` references; return list of `{"key": str, "has_default": bool, "default": str | None}`.

- **SPEC-ENV-02 (`.env*` File Extractor)**:
  - `extract_dotenv(file_path: str, content: str, boundary: str = "app_runtime") -> dict`:
    - Validate non-empty `file_path`, `isinstance(content, str)`, non-empty `boundary` (raise `ValueError` otherwise).
    - Strip leading UTF-8 BOM if present. Track optional section comments (`# [section]`) -> `enclosing_qualname = "dotenv:<section>"` (default `"dotenv:root"`).
    - For active `KEY=VALUE` or `export KEY=VALUE` lines (valid env key `[A-Za-z_][A-Za-z0-9_]*`), emit a `boundary_providers` fact via `schema_core.make_boundary_fact(..., contract_kind="env_var", kind="dotenv_declare", metadata={"default": parsed_val, "commented": False})`.
    - For commented template declarations (`# KEY=VALUE`), emit a `boundary_providers` fact with `kind="dotenv_commented_declare"` and `metadata={"default": parsed_val, "commented": True}`.
    - Return `{"consumers": [], "providers": providers, "blind_spots": []}` (deterministic order by line).
