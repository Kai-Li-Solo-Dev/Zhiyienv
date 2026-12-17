# Design: `js_ts_reader_core`

- **Module Path**: `zhiyienv/readers/js_ts_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`, `dataclasses`)
- **Dependencies**: `zhiyienv.core.schema_core` (`make_consumer`, `make_provider`, `make_launch_edge`, `make_blind_spot`, `normalize_snippet`)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Extraction Rules (`SPEC-JST-01`)
1. Offset-preserving comment stripping (`_strip_comments`). `enclosing_qualname = "<module>"`.
2. Consumers (`scope_id = f"file:{file_path}"`): `process.env.KEY` (`process_env_attr`), `process.env["KEY"]` (`process_env_subscript`), `import.meta.env.KEY` (`import_meta_env`), destructuring `const { A, B = "x" } = process.env` (`process_env_destructure`), trailing `??`/`||` defaults.
3. `spawn` / `execFile` (`scope_id = f"call:{file_path}:{line}"`): emits `launch_edge` (`repo_target`, `external_binary`, or `dynamic_target`) + `make_provider(..., kind="spawn_env")` for inline `env: { ... }` entries (`inherits_env=True` if `...process.env` or `env` omitted); `env: var` emits `indirect_spawn_env` blind spot.
4. Residual taint pass: unclaimed `process.env` / `import.meta.env` emits `make_blind_spot(rule_id="residual_env_taint", scope_id=f"file:{file_path}", detail="Unproven env reference", ...)`.
