# Unit Spec: `rust_reader_core`

- **Module Path**: `zhiyienv/readers/rust_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-RST-01 (Rust Consumers, `build.rs` Scope, `Command::env` Launch Edges & Residual Taint)**:
  - `extract_rust_env(file_path: str, content: str) -> dict`
  - Returns `{"consumers": [...], "providers": [...], "launch_edges": [...], "blind_spots": [...]}`.
  - Scope: if `file_path` ends with `build.rs`, `scope_id = f"cargo_build:{file_path}"`; otherwise `scope_id = f"file:{file_path}"`.
  - Extracts `env::var("K")`, `env::var_os("K")`, `option_env!("K")` (`had_default=True`), `env!("K")` (`had_default=False`).
  - Extracts `Command::new("cmd")...env("K", v)` as `provider` + `launch_edge(target_kind="external_binary", target_ref="cmd")` at `call:{file_path}:{line}`.
  - Any remaining unproven `env::var` / `env::var_os` / `env::vars` reference emits `blind_spot` (`residual_env_taint`).
