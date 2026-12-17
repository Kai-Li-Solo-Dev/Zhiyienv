# Unit Spec: `dotenv_reader_core`

- **Module Path**: `zhiyienv/readers/dotenv_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-ENV-01 (`.env*` Provider & Substitution Extractor)**:
  - `extract_dotenv(file_path: str, content: str) -> dict`
  - Returns `{"consumers": [...], "providers": [...], "launch_edges": [], "blind_spots": []}`.
  - `scope_id = f"dotenv:{file_path}"`.
  - Parses `KEY=value`, `export KEY=value`, quoted values, inline comments outside quotes, and records `default` when literal value is non-empty.
  - Emits consumers for `${OTHER}` substitutions inside values.
