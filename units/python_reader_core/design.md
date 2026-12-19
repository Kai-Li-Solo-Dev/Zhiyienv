# Design: `python_reader_core` (`zhiyienv/readers/python_reader_core.py`)

- **Layer**: Layer 1 (Pure Python 3.11+ stdlib `ast`, Zero I/O)
- **Dependencies**: `zhiyienv.core.schema_core` (`make_consumer`, `make_provider`, `make_launch_edge`, `make_blind_spot`, `normalize_snippet`)
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; summed function lines `<= 290`, total module `<= 350` lines.

## Architecture & Data Flow
1. `extract_python_env(file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None) -> dict`:
   - Calls `ast.parse(content, filename=file_path)`; on `SyntaxError`/`ValueError`, returns empty buckets with `parse_error`.
   - `spawn_boundaries` is accepted for config compatibility and checked in `_handle_subprocess_call` / `_resolve_argv_target` if a subprocess call matches a configured target; otherwise graph-level `spawn_boundaries` is applied in `execution_graph_core`.
2. Pass 1 (`_collect_imports`, `_collect_alias_edges`) + Pass 2 (`_propagate_aliases`, `_expr_env_kind`, `_is_env_ref`).
3. Pass 3: proven mutations (`_handle_proven_mutation`), consumers (`_handle_env_call`, `_handle_subscript_or_in`, `_handle_pydantic_class`), subprocess inline `dict(os.environ, K=v)` / `{**os.environ, "K": v}` providers + `launch_edge` (`_handle_subprocess_call`, `_extract_inline_env`, `_resolve_argv_target`).
4. Pass 4: mandatory residual taint pass (`_emit_residual_taint`).
