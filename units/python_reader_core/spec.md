# Unit Spec: `python_reader_core`

- **Module Path**: `zhiyienv/readers/python_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `ast`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-PYR-01 (AST Extraction, Alias Fixpoint & `enclosing_qualname`)**:
  - `extract_python_env(file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Parse with `ast.parse(content)`. On `SyntaxError`, return `{"consumers": [], "providers": [], "blind_spots": [], "parse_error": str(exc)}` (single channel `boundary_coverage`, NEVER duplicate into `blind_spots`).
    - Track `enclosing_qualname` (`<module>`, `func`, `Class.method`) for every node.
    - Propagate local env aliases via single-file fixpoint: direct assignment (`env = os.environ`), `IfExp` (`env = x if x is not None else os.environ`), `BoolOp` (`env = x or os.environ`), default argument (`def f(env=os.environ)`), and `NamedExpr` (`(e := os.environ)`).
    - Extract proven `boundary_consumers` (`os.getenv("K", ...)`, `os.environ.get("K", ...)`, `os.environ["K"]` in `ast.Load` context, `"K" in os.environ`, `os.environ.pop("K", ...)`, aliased calls, Pydantic `BaseSettings` annotated fields with optional `env_prefix`, and configured `wrapper_calls` with literal string key), recording `had_default: bool` and `default` in `metadata`.
    - Recognize in-process env mutations (`os.environ["K"] = v` where `ast.Subscript.ctx` is `ast.Store`, `del os.environ["K"]` where `ctx` is `ast.Del`, and `os.environ.setdefault("K", v)`) with literal string keys as proven env mutations: mark the `os.environ` reference as consumed so the residual taint pass does NOT flag it as `residual_env_taint` (and do NOT emit a consumer for writes/deletes).
    - Deduplicate same-key/same-scope reads on the same line (e.g. single comprehension containing both `"K" in os.environ` and `os.environ["K"]` emits one canonical consumer per `(enclosing_qualname, kind, key)` or distinct kind without duplicate verdicts).

- **SPEC-PYR-02 (Subprocess `code_spawn` Providers & `HD-ENV-2`)**:
  - Detect `dict(os.environ, K=v)` and `{**os.environ, "K": v}` passed directly as `env=` to `subprocess.run`/`Popen`/`call`/`check_call`/`check_output`:
    - Pure `dict(os.environ)` with no extra keys/mutations -> safe `passthrough` (emit neither consumer, provider, nor blind spot).
    - Resolve spawn target boundary (`HD-ENV-2`): check `spawn_boundaries` override first; else normalize interpreter argv (`python`, `python3`, `sys.executable`, `node`, `sh`, `bash` skipping `-u`/`-B` flags) handling both literal script paths (`child_process:<relpath>`) and `-m <pkg>` (`child_process:<pkg>`); external commands (`git`, `cargo`, `bwrap`, etc.) -> `external_process`; dynamic argv -> `boundary_blind_spot` (`dynamic_spawn_target`).
    - If a modified env dict is stored in a variable and passed later to a spawn call (`env=my_env`), emit `boundary_blind_spot` (`indirect_spawn_env`).

- **SPEC-PYR-03 (Mandatory Residual Taint Pass — Zero Silent False Clean)**:
  - Track every AST node referencing `os.environ` or `os.getenv` (or a tracked alias). Any reference NOT consumed by a proven consumer, provider, proven literal-key env write/delete (`os.environ["K"] = v` / `del os.environ["K"]`), or pure `dict(os.environ)` passthrough MUST emit a `schema_core.make_blind_spot(..., rule_id="residual_env_taint", ...)` (including dynamic keys `env.get(var)` or constant-table loops where keys cannot be statically proven).
  - Return `{"consumers": [...], "providers": [...], "blind_spots": [...], "parse_error": None}`.
