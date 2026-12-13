# reader_js_ts Specification

## Goal
Pure JS/TS reader for `zhiyienv` (zero I/O, zero LLM, Python stdlib `re` + `model` + `rules_default`). Extracts `process.env` and `import.meta.env` reads, writes, destructuring, and dynamic bracket access (`undecided`) from `.js`/`.ts`/`.jsx`/`.tsx`/`.mjs`/`.cjs` source text. Honestly reports `required=False` only when single-line syntax proves optionality, and `required=None` (`presence_unknown`) otherwise — never guesses `required=True`.

## Requirements
1. **Top-level entry (`scan_js_ts`)**:
   - Signature: `scan_js_ts(rel_path: str, text: str, base_boundary: str = "app_runtime", extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` if `rel_path` or `base_boundary` is not a non-empty `str` (after `.strip()`), `not isinstance(text, str)`, or `extra_external` is not `None | list[str]`.
   - Skip single-line comment lines (`stripped.startswith(("//", "*", "/*"))`).
   - Return `{"facts": list[dict], "undecided": list[dict], "partial_parse": []}` with `facts` and `undecided` in deterministic order (`(line, var/kind)`).

2. **Boundary classification for JS/TS vars**:
   - For any variable `var` from `src_expr` (`"process.env"` or `"import.meta.env"`):
     - If `is_builtin_var(var, extra_external)` → `"os_builtin"`.
     - Else if `base_boundary == "test"` → `"test"`.
     - Else if `src_expr == "import.meta.env"` or `is_frontend_var(var)` → `"frontend_build"`.
     - Else → `base_boundary`.

3. **Dot access, literal bracket access, and write detection**:
   - Match `(process\.env|import\.meta\.env)\.([A-Za-z_][A-Za-z0-9_]*)` and `(process\.env|import\.meta\.env)\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]`.
   - For dot access, if remaining text after match starts with `"="` and NOT `"=="`, set `role = "write"`, `required = None`, `default = None`; otherwise `role = "read"`. Write detection applies to dot access only; literal bracket assignments remain `"read"` in v1.
   - For reads, determine `(required, default)` honestly:
     - If text immediately after match starts with `||` or `??` followed by a single- or double-quoted string literal (`'...'` or `"..."`), extract the first quoted literal via non-greedy match (`r"^(?:\|\||\?\?)\s*(['\"])(.*?)\1"`) → `required=False, default=literal` (backtick template literals are not extracted as literal defaults in v1 and fall through to the next rule: `required=False, default=None`).
     - Else if text immediately after match starts with `||`, `??`, `?.`, or `?`, OR text immediately before match ends with `!`, `!!`, `Boolean(`, or `if (` / `if (!` → `required=False, default=None`.
     - Otherwise → `required=None, default=None` (honest `presence_unknown`).
   - Emit `make_fact(var, boundary, role, rel_path, line_no, stripped, required=required, default=default, source_rule=src_expr)`.

4. **Destructuring, dynamic bracket, & indirect env detection**:
   - Match `(?:const|let|var)\s*\{([^}]+)\}\s*=\s*(process\.env|import\.meta\.env)\b`: for each comma-separated entry (skipping rest `...`), extract key before `:`/`=`/whitespace; if `is_valid_env_name(key)`, emit `make_fact(key, boundary, "read", rel_path, line_no, stripped, required=(False if "=" in entry else None), source_rule=f"{src_expr}_destruct")`.
   - Match `(?:process\.env|import\.meta\.env)\[\s*([^'"\]\s][^\]]*)\]`: emit `make_undecided("dynamic_process_env", base_boundary, rel_path, line_no, stripped, reason="non-literal env bracket access")`.
   - Fail-closed indirect reference fallback: if a non-comment line produced neither `facts` nor `undecided`, strip any inline `//` comment (`stripped.split("//", 1)[0]`) and check `re.search(r"(?<!\.\.\.)\b(?:process\.env|import\.meta\.env)\b", code_part)` (excluding `...process.env` object spread); if matched (e.g. `const env = process.env;`), emit `make_undecided("indirect_js_env", base_boundary, rel_path, line_no, stripped, reason="indirect or aliased env object reference")`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Depends ONLY on Python stdlib (`re`), `model`, and `rules_default`.
