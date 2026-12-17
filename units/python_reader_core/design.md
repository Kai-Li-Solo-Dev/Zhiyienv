# Design: `python_reader_core`

- **Module**: `zhiyienv/readers/python_reader_core.py`
- **Imports**: `from __future__ import annotations`, `ast`, `from zhiyienv.core import schema_core`
- **Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API
- `extract_python_env(file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None) -> dict`

## Key Contracts
1. **Consumers**: `os.getenv`, `os.environ.get`, `os.environ["K"]` (`ast.Load`), `"K" in os.environ`, `os.environ.pop`, Pydantic `BaseSettings`, configured `wrapper_calls`, plus local alias fixpoint (`Assign`, `IfExp`, `BoolOp`, `NamedExpr`, fn defaults).
2. **Proven In-Process Env Mutations (No Consumer, No Blind Spot)**:
   - `os.environ["K"] = v` (`ast.Subscript` with `ast.Store`), `del os.environ["K"]` (`ast.Del`), and `os.environ.setdefault("K", v)` with non-empty literal string key `"K"`: mark the node and its env target in `consumed_ids` so residual taint does NOT emit `residual_env_taint`.
3. **Subprocess `code_spawn` (`HD-ENV-2`)**: pure `dict(os.environ)` passthrough, inline `dict(os.environ, K=v)` / `{**os.environ, "K": v}` providers, `indirect_spawn_env`, `dynamic_spawn_target`.
4. **Residual Taint Pass**: any unconsumed reference to `os.environ` / `os.getenv` / tracked alias emits `residual_env_taint`.
