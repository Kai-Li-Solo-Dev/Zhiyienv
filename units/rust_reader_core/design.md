# Design: `rust_reader_core`

- **Module Path**: `zhiyienv/readers/rust_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core` (`normalize_snippet`, `make_consumer`, `make_provider`, `make_launch_edge`, `make_blind_spot`)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Extraction Rules (`SPEC-RST-01`)
1. `_strip_comments`: preserves string literals and replaces `//` and `/* ... */` comments with matching newlines.
2. `_resolve_scope_id(file_path)`: returns `f"cargo_build:{file_path}"` if `file_path.endswith("build.rs")`, else `f"file:{file_path}"`.
3. `_extract_consumers`: `env::var("K")` (`rust_env_var`, `had_default=False`), `env::var_os("K")` (`rust_env_var_os`, `had_default=False`), `option_env!("K")` (`rust_option_env`, `had_default=True`), `env!("K")` (`rust_env_macro`, `had_default=False`). `enclosing_qualname="<module>"`, `norm_snippet=normalize_snippet(lines[line - 1])`.
4. `_extract_command_launches`: matches `Command::new("cmd")...env("K", v)`; sets `call_scope = f"call:{file_path}:{line}"`, emits `make_provider(..., scope_id=call_scope, kind="rust_command_env")` per key and `make_launch_edge(source_scope=call_scope, target_kind="external_binary", target_ref=cmd, inherits_env=True, ...)`.
5. `_extract_residual_taint`: scans unproven `env::var|var_os|vars|vars_os` and emits `make_blind_spot(rule_id="residual_env_taint", scope_id=scope_id, ..., detail=f"Unproven env::{fn_name} reference")`.
