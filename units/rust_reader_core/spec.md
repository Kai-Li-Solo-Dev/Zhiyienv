# Unit Spec: `rust_reader_core`

- **Module Path**: `zhiyienv/readers/rust_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RSR-01 (Rust Env Extraction & Residual Taint)**:
  - `extract_rust_env(file_path: str, content: str) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Strip `//` line comments and `/* ... */` block comments while preserving line numbers.
    - Extract proven `boundary_consumers`:
      - `env::var("KEY")`, `std::env::var("KEY")`, `env::var_os("KEY")`, `std::env::var_os("KEY")` -> `boundary="app_runtime"`, `metadata={"had_default": False}`.
      - `option_env!("KEY")` -> `boundary="app_runtime"`, `metadata={"had_default": True}`.
      - `env!("KEY")` -> `boundary="app_runtime"`, `metadata={"had_default": False}`.
    - Extract `boundary_providers`:
      - `.env("KEY", ...)` on `Command::new(...)` chains -> `boundary="external_process"` (or `child_process:<target>`).
    - **Mandatory Residual Taint Pass**: any remaining `env::var(`, `env::var_os(`, `env::vars(`, `env::vars_os(` not consumed as a literal key MUST emit `schema_core.make_blind_spot(..., rule_id="residual_env_taint", ...)`.
    - Return `{"consumers": [...], "providers": [...], "blind_spots": [...], "parse_error": None}`.
