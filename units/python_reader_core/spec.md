# Unit Spec: `python_reader_core`

- **Module Path**: `zhiyienv/readers/python_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `ast`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-PYR-01 (AST Consumers, Proven Mutations & Alias Fixpoint)**:
  - `extract_python_env(file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None) -> dict`
  - Returns `{"consumers": [...], "providers": [...], "launch_edges": [...], "blind_spots": [...], "parse_error": None | str}`.
  - Consumer `scope_id = f"file:{file_path}"`.
  - Propagates local env aliases (`Assign`, `AnnAssign`, `IfExp`, `BoolOp`, `NamedExpr`, fn defaults).
  - Extracts `os.getenv`, `os.environ.get`, `os.environ["K"]` (`ast.Load`), `"K" in os.environ`, `os.environ.pop`, Pydantic `BaseSettings`, and configured `wrapper_calls`.
  - Recognizes literal-key `os.environ["K"] = v` (`ast.Store`), `del os.environ["K"]` (`ast.Del`), and `os.environ.setdefault("K", v)` as proven mutations (no consumer, no blind spot).
- **SPEC-PYR-02 (Unified Subprocess `launch_edges` + `providers`)**:
  - For `subprocess.run`/`Popen`/`call`/`check_call`/`check_output` with `env=`:
    - Pure `dict(os.environ)` or `{**os.environ}` with no added keys -> passthrough (emit nothing).
    - Inline `dict(os.environ, K=v)` or `{**os.environ, "K": v}` -> use call scope `scope_id = f"call:{file_path}:{line}"`, emit one `provider` per added literal key at `scope_id`, AND emit one `launch_edge(source_scope=scope_id, target_kind=..., target_ref=...)`:
      - Interpreter (`python`/`python3`/`sys.executable`/`node`/`sh`/`bash` skipping `-u`/`-B`): `-m <pkg>` or script `<relpath>` -> `target_kind="repo_target"`, `target_ref=<pkg_or_path>`.
      - Literal external command (e.g. `git`, `gh`, `cargo`, `bwrap`) -> `target_kind="external_binary"`, `target_ref=<cmd>`.
      - Dynamic argv -> `target_kind="dynamic_target"` AND emit `blind_spot` (`dynamic_launch_target`).
    - Indirect variable `env=my_env` -> emit `blind_spot` (`indirect_spawn_env`).
- **SPEC-PYR-03 (Mandatory Residual Taint Pass)**:
  - Any unconsumed reference to `os.environ`, `os.getenv`, or a tracked alias emits `blind_spot` (`residual_env_taint`) at `scope_id = f"file:{file_path}"`.
