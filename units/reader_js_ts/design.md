# reader_js_ts Design

## Overview
Pure JS/TS reader for `zhiyienv`. Extracts `process.env` and `import.meta.env` reads, writes, destructuring, and dynamic bracket access (`undecided`) from `.js`/`.ts`/`.jsx`/`.tsx`/`.mjs`/`.cjs` source text. Zero I/O, zero LLM, Python stdlib `re` + `model` + `rules_default`.

## Fact / Undecided Dict Shapes
Every "fact" dict produced by `make_fact(...)` (imported from `model`) has exactly these 12 keys: `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`.

Every "undecided" dict produced by `make_undecided(...)` (imported from `model`) has exactly these 7 keys: `kind`, `boundary`, `file`, `line`, `snippet`, `fingerprint`, `reason`.

## Functions

### validate_scan_js_ts_args
- 拿到：rel_path: object, text: object, base_boundary: object, extra_external: object
- 交出：None (raises ValueError on bad input)
- 要做的事：build `checks = ((not is_nonempty_str(rel_path), "invalid rel_path"), (not isinstance(text, str), "invalid text"), (not is_nonempty_str(base_boundary), "invalid base_boundary"), (extra_external is not None and not (isinstance(extra_external, list) and all(map(lambda x: isinstance(x, str), extra_external))), "invalid extra_external"))`; loop `for bad, msg in checks:` and `if bad: raise ValueError(msg)`; return None.
- 例子：validate_scan_js_ts_args("a.js", "x", "app_runtime", None) → None; validate_scan_js_ts_args("", "x", "app_runtime", None) → raises ValueError

### classify_js_boundary
- 拿到：var: str, src_expr: str, base_boundary: str, extra_external: list[str] | None
- 交出：str — one of "os_builtin", "test", "frontend_build", base_boundary
- 要做的事：if is_builtin_var(var, extra_external) then return "os_builtin"; if base_boundary == "test" then return "test"; if src_expr == "import.meta.env" or is_frontend_var(var) then return "frontend_build"; return base_boundary
- 例子：classify_js_boundary("PATH", "process.env", "app_runtime", None) → "os_builtin"; classify_js_boundary("VITE_API", "import.meta.env", "app_runtime", None) → "frontend_build"

### determine_required_default
- 拿到：after: str (already lstripped), before: str (already rstripped)
- 交出：tuple[bool | None, str | None]
- 要做的事：`m = re.match(r"^(?:\|\||\?\?)\s*(['\"])(.*?)\1", after)`; if `m`: return `(False, m.group(2))`; if `after.startswith(("||", "??", "?.", "?")) or before.endswith(("!", "Boolean(", "if (", "if (!"))`: return `(False, None)`; return `(None, None)`.
- 例子：determine_required_default('|| "x"', "") → (False, "x"); determine_required_default("", "if (") → (False, None); determine_required_default("", "") → (None, None)

### extract_dot_and_bracket_facts
- 拿到：rel_path: str, line_no: int, stripped: str, base_boundary: str, extra_external: list[str] | None
- 交出：list[dict] — each fact dict has exactly these 12 keys: `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`.
- 要做的事：facts = []; for m in DOT_RE.finditer(stripped): src_expr = m.group(1); var = m.group(2); after = stripped[m.end():].lstrip(); before = stripped[:m.start()].rstrip(); if after.startswith("=") and not after.startswith("==") then role="write", required=None, default=None; else role="read", (required, default) = determine_required_default(after, before); boundary = classify_js_boundary(var, src_expr, base_boundary, extra_external); facts.append(make_fact(var, boundary, role, rel_path, line_no, stripped, required=required, default=default, source_rule=src_expr)); for m in BRACKET_RE.finditer(stripped): src_expr = m.group(1); var = m.group(2); after = stripped[m.end():].lstrip(); before = stripped[:m.start()].rstrip(); (required, default) = determine_required_default(after, before); boundary = classify_js_boundary(var, src_expr, base_boundary, extra_external); facts.append(make_fact(var, boundary, "read", rel_path, line_no, stripped, required=required, default=default, source_rule=src_expr)); return facts
- 例子：extract_dot_and_bracket_facts("a.js", 1, "process.env.FOO", "app_runtime", None) → [{"var": "FOO", "boundary": "app_runtime", "role": "read", "file": "a.js", "line": 1, "snippet": "process.env.FOO", "required": None, "default": None, "source_rule": "process.env", "service": None, "is_override": False}]

### extract_destructuring_facts
- 拿到：rel_path: str, line_no: int, stripped: str, base_boundary: str, extra_external: list[str] | None
- 交出：list[dict] — each fact dict has exactly these 12 keys: `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`.
- 要做的事：facts = []; for m in DESTRUCT_RE.finditer(stripped): src_expr = m.group(2); for raw_entry in m.group(1).split(","): entry = raw_entry.strip(); key = re.split(r"[:=\s]", entry, maxsplit=1)[0]; if is_valid_env_name(key): boundary = classify_js_boundary(key, src_expr, base_boundary, extra_external); req = False if "=" in entry else None; facts.append(make_fact(key, boundary, "read", rel_path, line_no, stripped, required=req, source_rule=f"{src_expr}_destruct")); return facts
- 例子：extract_destructuring_facts("a.js", 1, "const { FOO, BAR = 'x' } = process.env;", "app_runtime", None) → [{"var": "FOO", "boundary": "app_runtime", "role": "read", "file": "a.js", "line": 1, "snippet": "const { FOO, BAR = 'x' } = process.env;", "required": None, "default": None, "source_rule": "process.env_destruct", "service": None, "is_override": False}, {"var": "BAR", "boundary": "app_runtime", "role": "read", "file": "a.js", "line": 1, "snippet": "const { FOO, BAR = 'x' } = process.env;", "required": False, "default": None, "source_rule": "process.env_destruct", "service": None, "is_override": False}]

### extract_dynamic_bracket_undecided
- 拿到：rel_path: str, line_no: int, stripped: str, base_boundary: str
- 交出：list[dict] — each undecided dict has exactly these 7 keys: `kind`, `boundary`, `file`, `line`, `snippet`, `fingerprint`, `reason`.
- 要做的事：return [make_undecided("dynamic_process_env", base_boundary, rel_path, line_no, stripped, reason="non-literal env bracket access") for _ in DYNAMIC_RE.finditer(stripped)]
- 例子：extract_dynamic_bracket_undecided("a.js", 1, "process.env[foo]", "app_runtime") → [{"kind": "dynamic_process_env", "boundary": "app_runtime", "file": "a.js", "line": 1, "snippet": "process.env[foo]", "reason": "non-literal env bracket access"}]

### scan_js_line
- 拿到：rel_path: str, line_no: int, stripped: str, base_boundary: str, extra_external: list[str] | None
- 交出：tuple[list[dict], list[dict]] — `(facts, undecided)`. Each fact dict has keys `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`. Each undecided dict has keys `kind`, `boundary`, `file`, `line`, `snippet`, `fingerprint`, `reason`.
- 要做的事：facts = extract_dot_and_bracket_facts(rel_path, line_no, stripped, base_boundary, extra_external); facts.extend(extract_destructuring_facts(rel_path, line_no, stripped, base_boundary, extra_external)); undecided = extract_dynamic_bracket_undecided(rel_path, line_no, stripped, base_boundary); code_part = stripped.split("//", 1)[0]; if (not facts, not undecided, bool(re.search(r"(?<!\.\.\.)\b(?:process\.env|import\.meta\.env)\b", code_part))) == (True, True, True): undecided.append(make_undecided("indirect_js_env", base_boundary, rel_path, line_no, stripped, reason="indirect or aliased env object reference")); return (facts, undecided)
- 例子：scan_js_line("a.js", 1, "const x = process.env.FOO;", "app_runtime", None) → ([fact with var="FOO"], []); scan_js_line("a.js", 1, "const env = process.env;", "app_runtime", None) → ([], [undecided with kind="indirect_js_env"])

### scan_js_ts
- 拿到：rel_path: str, text: str, base_boundary: str = "app_runtime", extra_external: list[str] | None = None
- 交出：dict with exactly these keys:
  - `"facts"`: list[dict] — each fact dict has keys `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`.
  - `"undecided"`: list[dict] — each undecided dict has keys `kind`, `boundary`, `file`, `line`, `snippet`, `fingerprint`, `reason`.
  - `"partial_parse"`: list — always `[]`.
- 要做的事：call validate_scan_js_ts_args(rel_path, text, base_boundary, extra_external); initialize facts=[] and undecided=[]; loop over enumerate(text.splitlines(), 1) as (line_no, line); stripped = line.strip(); if stripped is empty or stripped.startswith(("//", "*", "/*")) then continue; call scan_js_line(rel_path, line_no, stripped, base_boundary, extra_external) returning (f, u); extend facts with f and undecided with u; after loop, sort facts by (x["line"], x["var"]) and undecided by (x["line"], x["kind"]); return {"facts": facts, "undecided": undecided, "partial_parse": []}
- 例子：scan_js_ts("src/a.js", "const x = process.env.FOO;\n") → {"facts": [{"var": "FOO", "boundary": "app_runtime", "role": "read", "file": "src/a.js", "line": 1, "snippet": "const x = process.env.FOO;", "required": None, "default": None, "source_rule": "process.env", "service": None, "is_override": False}], "undecided": [], "partial_parse": []}; scan_js_ts("src/a.js", "process.env[foo]\n") → {"facts": [], "undecided": [{"kind": "dynamic_process_env", "boundary": "app_runtime", "file": "src/a.js", "line": 1, "snippet": "process.env[foo]", "reason": "non-literal env bracket access"}], "partial_parse": []}

## Requirement Coverage
- 1: scan_js_ts, validate_scan_js_ts_args
- 2: classify_js_boundary
- 3: extract_dot_and_bracket_facts, determine_required_default
- 4: extract_destructuring_facts, extract_dynamic_bracket_undecided
