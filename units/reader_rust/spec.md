# reader_rust Specification

## Goal
Pure Rust reader for `zhiyienv` (zero I/O, zero LLM, Python stdlib `re` + `model` + `rules_default`). Extracts `env::var`, `env::var_os`, `option_env!`, `env!`, and dynamic `env::var(...)` (`undecided`) from `.rs` source text.

## Requirements
1. **Top-level entry (`scan_rust`)**:
   - Signature: `scan_rust(rel_path: str, text: str, base_boundary: str = "app_runtime", extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` if `rel_path` or `base_boundary` is not a non-empty `str` (after `.strip()`), `not isinstance(text, str)`, or `extra_external` is not `None | list[str]`.
   - Skip line comments (`stripped.startswith("//")`).
   - Return `{"facts": list[dict], "undecided": list[dict], "partial_parse": []}` sorted by `(line, var/kind)`.

2. **Runtime `env::var` / `env::var_os` extraction**:
   - Match `(?:std::env::|env::)(var|var_os)\(\s*"([^"]+)"\s*\)`.
   - If captured name passes `is_valid_env_name`:
     - `boundary = "os_builtin" if is_builtin_var(var, extra_external) else base_boundary`.
     - `required = True` if `".unwrap()"` or `".expect("` appears on the line else `False`.
     - Emit `make_fact(var, boundary, "read", rel_path, line_no, stripped, required=required, source_rule="rust_env")`.

3. **Compile-time `env!` / `option_env!` macro extraction**:
   - Match `(option_env|env)!\(\s*"([^"]+)"\s*\)`.
   - If captured name passes `is_valid_env_name`:
     - `boundary = "os_builtin" if is_builtin_var(var, extra_external) else ("container_build" if macro == "option_env" else base_boundary)`.
     - `required = (macro == "env")`.
     - Emit `make_fact(var, boundary, "read", rel_path, line_no, stripped, required=required, source_rule=f"{macro}!")`.

4. **Dynamic Rust env call detection**:
   - Match `(?:std::env::|env::)(?:var|var_os)\(\s*([^"\)\s][^\)]*)\)`.
   - Emit `make_undecided("dynamic_rust_env", base_boundary, rel_path, line_no, stripped, reason="non-literal env var name")`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Depends ONLY on Python stdlib (`re`), `model`, and `rules_default`.
