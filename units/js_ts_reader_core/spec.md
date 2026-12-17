# Unit Spec: `js_ts_reader_core`

- **Module Path**: `zhiyienv/readers/js_ts_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-JST-01 (JS/TS Consumers, Spawn Launch Edges & Residual Taint)**:
  - `extract_js_ts_env(file_path: str, content: str) -> dict`
  - Returns `{"consumers": [...], "providers": [...], "launch_edges": [...], "blind_spots": [...]}`.
  - Extracts `process.env.KEY`, `process.env["KEY"]`, `import.meta.env.KEY`, and `const { A, B } = process.env` at `scope_id = f"file:{file_path}"`.
  - Extracts `spawn("cmd", [...], { env: { ...process.env, K: v } })` / `execFile` as `providers` + `launch_edge` at `call:{file_path}:{line}`.
  - Any remaining unproven `process.env` / `import.meta.env` reference emits `blind_spot` (`residual_env_taint`).
