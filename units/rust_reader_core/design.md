# Design: `rust_reader_core`

- **Module**: `zhiyienv/readers/rust_reader_core.py`
- **Imports**: `from __future__ import annotations`, `re`, `from zhiyienv.core import schema_core`
- **Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API

- `extract_rust_env(file_path: str, content: str) -> dict`
  - Validates `isinstance(file_path, str) and bool(file_path)` and `isinstance(content, str)`; raises `ValueError` otherwise.
  - Strips `//` line comments and `/* ... */` block comments while preserving `\n` characters (and preserving string literals `"..."`).
  - Returns `{"consumers": [...], "providers": [...], "blind_spots": [...], "parse_error": None}`.

## Canonical Field Contracts (Verbatim)

All facts use `contract_kind = "env_var"`, `origin = "static"`, and `enclosing_qualname = "<module>"`.
`line` is 1-based (`stripped[:start].count("\n") + 1`).
`norm_snippet` is `schema_core.normalize_snippet(...)` of the matched call/macro/chain.

### 1. `boundary_consumers` (`schema_core.make_boundary_fact`)
All consumers use `boundary = "app_runtime"`.

| Form | `kind` | `key` | `metadata` (exact keys) |
|---|---|---|---|
| `env::var("KEY")` / `std::env::var("KEY")` | `"rust_env_var"` | `"KEY"` | `{"had_default": False}` |
| `env::var_os("KEY")` / `std::env::var_os("KEY")` | `"rust_env_var_os"` | `"KEY"` | `{"had_default": False}` |
| `option_env!("KEY")` | `"rust_option_env_macro"` | `"KEY"` | `{"had_default": True}` |
| `env!("KEY")` | `"rust_env_macro"` | `"KEY"` | `{"had_default": False}` |

- Note: `env!("KEY")` must not match `option_env!("KEY")` (use negative lookbehind `(?<![a-zA-Z0-9_])`).
- Track occurrence counts per `("boundary_consumers", "env_var", file_path, "<module>", kind, key)` for `ordinal`.

### 2. `boundary_providers` (`schema_core.make_boundary_fact`)
Detect `.env("KEY", ...)` on `Command::new(...)` chains (within the same `;`-terminated statement):
- Target boundary resolution from `Command::new(<arg>)`:
  - If `<arg>` is a literal string in `{"python", "python3", "node", "sh", "bash"}`: `boundary = f"child_process:{cmd}"`.
  - Otherwise (e.g. `"git"`, `"cargo"`, `"bwrap"`, or dynamic `<arg>`): `boundary = "external_process"`.
- For each `.env("KEY", ...)` in the chain:
  - `kind = "rust_command_env"`
  - `norm_snippet` = `schema_core.normalize_snippet(chain_prefix_up_to_env_call)` (e.g. `Command::new("git").env("GIT_PAGER", "cat")`)
  - `metadata = {"spawn_fn": "Command::new"}`

### 3. Mandatory Residual Taint Pass
- Find all occurrences of `(?:std::)?env::(?:var|var_os|vars|vars_os)\([^)]*\)` in the comment-stripped text.
- Any occurrence whose `(start, end)` span is NOT covered by a proven `rust_env_var` or `rust_env_var_os` consumer MUST emit `schema_core.make_blind_spot` with:
  - `rule_id = "residual_env_taint"`
  - `boundary = "app_runtime"`
  - `norm_snippet` = `schema_core.normalize_snippet(match_text)`
  - `detail = f"Unproven env reference: {norm_snippet}"`
