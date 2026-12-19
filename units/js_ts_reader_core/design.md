# Design: `js_ts_reader_core`

- **Module**: `zhiyienv/readers/js_ts_reader_core.py`
- **Imports**: `from __future__ import annotations`, `re`, `from zhiyienv.core import schema_core`
- **Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API

- `extract_js_ts_env(file_path: str, content: str) -> dict`
  - Validates `isinstance(file_path, str) and bool(file_path)` and `isinstance(content, str)`; raises `ValueError` otherwise.
  - Strips `//` line comments and `/* ... */` block comments while preserving `\n` characters (and preserving string literals `"..."`, `'...'`, `` `...` ``).
  - Returns `{"consumers": [...], "providers": [...], "blind_spots": [...], "parse_error": None}`.

## Canonical Field Contracts (Verbatim)

All facts use `contract_kind = "env_var"`, `origin = "static"`, and `enclosing_qualname = "<module>"`.
`line` is 1-based (`stripped[:start].count("\n") + 1`).
`norm_snippet` is `schema_core.normalize_snippet(...)` of the matched expression/statement.

### 1. `boundary_consumers` (`schema_core.make_boundary_fact`)

| Form | `kind` | `boundary` | `key` | `metadata` (exact keys) |
|---|---|---|---|---|
| `process.env.KEY` | `"process_env_member"` | `"app_runtime"` | `"KEY"` | `{"had_default": None, "required": None}` |
| `process.env["KEY"]` / `process.env['KEY']` | `"process_env_subscript"` | `"app_runtime"` | `"KEY"` | `{"had_default": None, "required": None}` |
| `import.meta.env.KEY` | `"import_meta_env_member"` | `"frontend_build"` | `"KEY"` | `{"had_default": None, "required": None}` |
| `import.meta.env["KEY"]` / `import.meta.env['KEY']` | `"import_meta_env_subscript"` | `"frontend_build"` | `"KEY"` | `{"had_default": None, "required": None}` |
| `const { A, B: alias, C = "x" } = process.env` | `"process_env_destructure"` | `"app_runtime"` | `"A"`, `"B"`, `"C"` | `{"had_default": True if "= ..." else None, "required": None}` |
| `const { A, B: alias, C = "x" } = import.meta.env` | `"import_meta_env_destructure"` | `"frontend_build"` | `"A"`, `"B"`, `"C"` | `{"had_default": True if "= ..." else None, "required": None}` |

- Note on destructuring `norm_snippet`: use the full destructuring statement/clause (e.g. `const { HOST, PORT = "3000" } = process.env;`).
- Track occurrence counts per `("boundary_consumers", "env_var", file_path, "<module>", kind, key)` for `ordinal`.

### 2. `boundary_providers` (`schema_core.make_boundary_fact`)
Detect `spawn(<cmd>, ..., { env: { ...process.env, KEY: val, ... } })`:
- Known external commands (`{"git", "cargo", "bwrap", "docker", "curl", "ssh"}`): `boundary = "external_process"`.
- Otherwise: `boundary = "child_process:js_spawn"`.
- For each literal key `KEY` in the `{ ...process.env, KEY: ... }` object literal (excluding `...process.env`):
  - `kind = "js_spawn_env"`
  - `norm_snippet` = the `spawn(...)` call expression
  - `metadata = {"spawn_fn": "spawn"}`
- Mark the `process.env` span inside `...process.env` as consumed.

### 3. Mandatory Residual Taint Pass
- Find all occurrences of `process.env` and `import.meta.env` in the comment-stripped text.
- Any occurrence whose `(start, end)` span does NOT overlap a consumed span (from proven consumers or `...process.env` in `spawn`) MUST emit `schema_core.make_blind_spot` with:
  - `rule_id = "residual_env_taint"`
  - `boundary = "app_runtime"` (for `process.env`) or `"frontend_build"` (for `import.meta.env`)
  - `norm_snippet` = `schema_core.normalize_snippet(line_text_or_expr)` (specifically the enclosing line trimmed if assignment/statement like `const envRef = process.env;`, or the bracket expression like `process.env[dynamicKey]`)
  - `detail = f"Unproven env reference: {norm_snippet}"`
