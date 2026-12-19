# Unit Spec: `js_ts_reader_core`

- **Module Path**: `zhiyienv/readers/js_ts_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-JSR-01 (JS/TS Env Extraction & Honest `required=None`)**:
  - `extract_js_ts_env(file_path: str, content: str) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Strip single-line `//` and block `/* ... */` comments while preserving line numbers.
    - Extract proven `boundary_consumers`:
      - `process.env.KEY`, `process.env["KEY"]`, `process.env['KEY']` -> `boundary="app_runtime"`, `metadata={"had_default": None, "required": None}` (honest `presence_unknown`).
      - `import.meta.env.KEY` -> `boundary="frontend_build"`, `metadata={"had_default": None, "required": None}`.
      - Destructuring `const { A, B: alias, C = "x" } = process.env` (or `import.meta.env`) -> one consumer per key (`had_default=True` if `=` default present, else `None`).
    - Extract `boundary_providers`: `spawn(..., { env: { ...process.env, KEY: ... } })` -> `boundary="child_process:js_spawn"` (or `external_process` for known external command).
    - **Mandatory Residual Taint Pass**: any remaining `process.env` or `import.meta.env` reference not consumed above (e.g. `process.env[dynamicKey]`, `const e = process.env`) MUST emit `schema_core.make_blind_spot(..., rule_id="residual_env_taint", ...)`.
    - Return `{"consumers": [...], "providers": [...], "blind_spots": [...], "parse_error": None}`.
