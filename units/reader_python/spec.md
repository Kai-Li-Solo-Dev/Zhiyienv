# reader_python Specification

## Goal
Pure Python AST reader for `zhiyienv` (zero I/O, zero LLM, Python stdlib `ast` + `model` + `rules_default`). Extracts environment-variable `Fact`s and `Undecided` blind spots from Python source text: `os.getenv`, `os.environ.get`/`pop`, `os.environ["KEY"]` (distinguishing `ast.Load` reads from `ast.Store`/`ast.Del` writes), and Pydantic `BaseSettings` class fields (name, required/default, `env_prefix`).

## Requirements
1. **Top-level entry (`scan_python`)**:
   - Signature: `scan_python(rel_path: str, text: str, base_boundary: str = "app_runtime", extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` if `rel_path` or `base_boundary` is not a non-empty `str` (after `.strip()`), `not isinstance(text, str)`, or `extra_external` is not `None | list[str]`.
   - Parse `text` with `ast.parse(text)`. If `SyntaxError` is raised:
     - Return `{"facts": [], "undecided": [make_undecided("python_syntax_error", base_boundary, rel_path, 1, "SyntaxError", reason="failed to parse Python AST")], "partial_parse": [{"path": rel_path.strip(), "reason": "python_syntax_error"}]}`.
   - Otherwise return `{"facts": list[dict], "undecided": list[dict], "partial_parse": []}` with `facts` and `undecided` sorted by `(line, var/kind)`.

2. **`os.getenv` / `os.environ.get` / `os.environ.pop` / `os.environ.setdefault` / `in os.environ` extraction & fallback**:
   - Resolve import aliases (`from os import getenv, environ`, `import os as o`) and membership tests (`"X" in os.environ` mapped to `os.environ.__contains__`).
   - Detect calls `os.getenv(...)`, `os.environ.get(...)`, `os.environ.pop(...)`, `os.environ.setdefault(...)`, and `os.environ.__contains__(...)` with at least 1 positional arg.
   - If arg 0 is a string literal (`ast.Constant` with `isinstance(val, str)` and `is_valid_env_name(val)`):
     - Extract optional literal string default from arg 1 (`ast.Constant` with non-`None` scalar value converted via `str(...)`, else `None`).
     - Compute `boundary = "os_builtin" if is_builtin_var(var, extra_external) else base_boundary`.
     - Emit `make_fact(var, boundary, "read", rel_path, node.lineno, snippet, required=False, default=default, source_rule=fn_name)`.
   - If arg 0 is NOT a string literal (e.g. f-string, variable, concatenation):
     - Emit `make_undecided(f"dynamic_{fn_name}", base_boundary, rel_path, node.lineno, snippet, reason="non-literal env var name")`.
   - **No-false-clean fallback**: if a call name is NOT in the supported list above, but contains `"getenv"` or `"environ"` (case-insensitive) and `line >= 1`, emit `make_undecided(f"unresolved_{fn_name}", base_boundary, rel_path, node.lineno, snippet, reason="unrecognized env lookup")` instead of silently ignoring it.

3. **`os.environ[...]` subscript extraction (Load vs Store/Del)**:
   - Detect `os.environ[slice]`.
   - Determine `role = "write"` if `isinstance(node.ctx, (ast.Store, ast.Del))` else `"read"`.
   - If `slice` is a string literal passing `is_valid_env_name`:
     - Compute `boundary = "os_builtin" if is_builtin_var(var, extra_external) else base_boundary`.
     - Emit `make_fact(var, boundary, role, rel_path, node.lineno, snippet, required=(True if role == "read" else None), source_rule="os.environ[]")`.
   - Otherwise emit `make_undecided(f"dynamic_os_environ_{role}", base_boundary, rel_path, node.lineno, snippet, reason="non-literal subscript key")`.

4. **Pydantic `BaseSettings` class extraction**:
   - For any `ast.ClassDef` whose base classes include `"BaseSettings"` (via `ast.unparse(base)`):
     - Extract `env_prefix` (default `""`) from `model_config = SettingsConfigDict(env_prefix="...")` or nested `class Config: env_prefix = "..."`.
     - If `env_nested_delimiter` is set in `model_config`, emit `make_undecided("pydantic_nested_settings", base_boundary, rel_path, node.lineno, snippet, reason="nested env delimiter")`.
     - For each annotated field (`ast.AnnAssign` with `ast.Name` target) where field name does not start with `"_"`, is not `"model_config"`, and annotation does not contain `"ClassVar"`:
       - Compute `env_name = (prefix + field_name).upper()`.
       - Determine `required` and `default`: no assigned value → `required=True, default=None`; `ast.Constant` value → `required=False, default=(None if val is None else str(val))`; `Field(...)` call → `required=False` if `default`/`default_factory` kwarg or non-`Ellipsis` first positional arg is present else `True`.
       - **Pydantic alias handling**: when `Field(...)` has `alias` or `validation_alias` (`alias` takes precedence over `validation_alias` if both are present):
         - If its value is a literal non-empty valid env-name string, use that exact string as `env_name` (NO `env_prefix` prepended) and emit the `read` fact with NO `undecided`.
         - Otherwise (non-string alias such as `AliasChoices`/`AliasPath`, or empty/invalid string), emit `make_undecided("pydantic_field_alias", base_boundary, rel_path, stmt.lineno, snippet, reason="field alias")` and do NOT emit a wrong `prefix + field_name` fact.
       - Compute `boundary = "os_builtin" if is_builtin_var(env_name, extra_external) else base_boundary`.
       - Emit `make_fact(env_name, boundary, "read", rel_path, stmt.lineno, snippet, required=required, default=default, source_rule="pydantic_base_settings")`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Depends ONLY on Python stdlib (`ast`), `model`, and `rules_default`.
- Every function in this unit MUST accept and return ONLY JSON-serializable values (`str`, `int`, `float`, `bool`, `None`, `list`, `dict`) — NEVER raw `ast.AST` node objects as function arguments or return values, so every function is directly testable with JSON test cases. Keep the function list compact (around 8–12 functions), parsing `text: str` with `ast.parse` inside the extractor functions or converting AST items into plain dicts.
