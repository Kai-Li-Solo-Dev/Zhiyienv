# store — design (thin I/O persistence + repo walker)

All functions below assume the imports from `import.txt` are in scope (`json`, `os`, `tomllib`,
`is_nonempty_str`, `is_str_map`, `make_decision`, `normalize_str_list`,
`_validate_extra_external`, `_validate_service_owners`, `classify_unsupported_file`).

Conventions used everywhere and asserted by tests:

- Relative paths handed around are **POSIX-style** (`"/"` separators, no leading `"./"`), produced by `_walk_files`.
- Exclusion `rule` strings are exactly: `"excluded_dir"` (a path component matched a built-in/custom
  exclude dir), `"excluded_file"` (file name matched the self-output/custom exclude file set),
  `"max_file_bytes"` (file bigger than `max_file_bytes`).
- `ValueError` messages are exactly the literals quoted in each function's steps.
- JSON is always written as `json.dumps(obj, indent=2, ensure_ascii=False) + "\n"`.
- Returned write paths are exactly `os.path.join(repo_path, <file name>)` using the caller's
  `repo_path` string verbatim (no `abspath`, no `resolve`).

### _require_nonempty_path
- 拿到：`repo_path: object` (any value, including `None`, `int`, `""`)
- 交出：`str` (the value unchanged); raises `ValueError` when invalid
- 要做的事：
  1. If `not is_nonempty_str(repo_path)` → `raise ValueError("repo_path must be a non-empty string")`.
  2. `return repo_path`.
- 例子：
  - `_require_nonempty_path("/tmp/r")` → `"/tmp/r"`.
  - `_require_nonempty_path("")` → `ValueError("repo_path must be a non-empty string")`.
  - `_require_nonempty_path(None)` → `ValueError("repo_path must be a non-empty string")`.

### _walk_files
- 拿到：`repo_path: str` (already validated directory)
- 交出：`list[str]` — every file's POSIX relative path under `repo_path`, sorted ascending
- 要做的事：
  1. `out = []`.
  2. `for root, dirs, files in os.walk(repo_path):` (default `followlinks=False`; do NOT prune excluded dirs here — excluded dirs must still be walked so their files can be reported).
     a. `dirs.sort()`.
     b. `rel_root = os.path.relpath(root, repo_path)`; `prefix = ""` if `rel_root == "."` else `rel_root.replace(os.sep, "/") + "/"`.
     c. `for name in sorted(files): out.append(prefix + name)`.
  3. `return sorted(out)`.
- 例子：
  - repo containing `app.py`, `src/a.py`, `node_modules/x.js` → `["app.py", "node_modules/x.js", "src/a.py"]`.
  - empty repo → `[]`.

### _dir_exclusion_rule
- 拿到：`rel_path: str`, `exclude_dirs: set[str]`
- 交出：`str | None` — the literal `"excluded_dir"` on a hit, else `None`
- 要做的事：
  1. `parts = rel_path.split("/")[:-1]` (folder components only; the file name is dropped).
  2. `for part in parts:` if `part in exclude_dirs` → `return "excluded_dir"`.
  3. `return None`.
- 例子：
  - `_dir_exclusion_rule("node_modules/x.js", {"node_modules"})` → `"excluded_dir"`.
  - `_dir_exclusion_rule("a/src/b.py", {"src"})` → `"excluded_dir"`.
  - `_dir_exclusion_rule("a/b.py", {"build"})` → `None`.

### _special_name_kind
- 拿到：`name: str` (already lowercased file name, e.g. `"dockerfile"`)
- 交出：`str | None` — `"env_file"`, `"dockerfile"`, or `None`
- 要做的事：
  1. If `name == ".env"` or `name.startswith(".env.")` → `return "env_file"`.
  2. If `name == "dockerfile"` or `name.startswith("dockerfile.")` or `name.endswith(".dockerfile")` → `return "dockerfile"`.
  3. `return None`.
- 例子：
  - `".env"` → `"env_file"`; `".env.production"` → `"env_file"`.
  - `"dockerfile"` → `"dockerfile"`; `"dockerfile.dev"` → `"dockerfile"`; `"api.dockerfile"` → `"dockerfile"`.
  - `"main.py"` → `None`.

### _file_kind
- 拿到：`rel_path: str`
- 交出：`str | None` — one of `"python"`, `"js_ts"`, `"rust"`, `"env_file"`, `"dockerfile"`, `"compose"`, `"ci"`, or `None`
- 要做的事：
  1. `name = rel_path.rsplit("/", 1)[-1].lower()`.
  2. Build the local dict `kinds = {".py": "python", ".js": "js_ts", ".ts": "js_ts", ".jsx": "js_ts", ".tsx": "js_ts", ".mjs": "js_ts", ".cjs": "js_ts", ".rs": "rust"}`; `found = kinds.get(os.path.splitext(name)[1]) or _special_name_kind(name)`.
  3. If `found is not None` → `return found`.
  4. If `not name.endswith((".yml", ".yaml"))` → `return None`.
  5. If `"compose" in name` → `return "compose"`.
  6. If `rel_path.startswith(".github/workflows/")` → `return "ci"`.
  7. `return None`.
- 例子：
  - `"app.py"` → `"python"`; `"src/ui/App.tsx"` → `"js_ts"`; `"lib.rs"` → `"rust"`.
  - `".env"` → `"env_file"`; `".env.local"` → `"env_file"`.
  - `"Dockerfile"` → `"dockerfile"`; `"docker-compose.yml"` → `"compose"`.
  - `".github/workflows/ci.yml"` → `"ci"`.
  - `"README.md"` → `None`.

### _classify
- 拿到：`rel_path: str`
- 交出：`tuple[str, dict | None]` — first element is a kind, `"skip"`, or `"unsupported"`; second is the unsupported record `{"path": rel_path, "rule": <rule>}` only for `"unsupported"`, else `None`
- 要做的事：
  1. `kind = _file_kind(rel_path)`; if `kind is not None` → `return (kind, None)`.
  2. `rule = classify_unsupported_file(rel_path)` (sibling helper — do not re-implement).
  3. If `rule is None` → `return ("skip", None)`.
  4. `return ("unsupported", {"path": rel_path, "rule": rule})`.
- 例子：
  - `_classify("app.py")` → `("python", None)`.
  - `_classify("notes.xyz")` when `classify_unsupported_file("notes.xyz") == "unknown_ext"` → `("unsupported", {"path": "notes.xyz", "rule": "unknown_ext"})`.
  - `_classify("README")` when `classify_unsupported_file("README") is None` → `("skip", None)`.

### _safe_size
- 拿到：`full_path: str`
- 交出：`tuple[int, str]` — `(size_in_bytes, "")` on success, `(-1, str(exc))` on failure
- 要做的事：
  1. `try:` `return (os.path.getsize(full_path), "")`.
  2. `except OSError as exc:` `return (-1, str(exc))`.
- 例子：
  - `_safe_size("/repo/app.py")` (12-byte file) → `(12, "")`.
  - `_safe_size("/repo/missing.py")` → `(-1, "[Errno 2] No such file or directory: '/repo/missing.py'")`.

### _read_text
- 拿到：`full_path: str`
- 交出：`tuple[str | None, str]` — `(text, "")` on success, `(None, str(exc))` on failure
- 要做的事：
  1. `try:` open `full_path` in `"r"` with `encoding="utf-8"`, `return (fh.read(), "")`.
  2. `except (OSError, UnicodeError) as exc:` `return (None, str(exc))`.
- 例子：
  - `_read_text("/repo/.env")` → `("A=1\n", "")`.
  - `_read_text("/repo/binary.py")` (invalid UTF-8) → `(None, "'utf-8' codec can't decode byte ...")`.

### _file_record
- 拿到：`repo_path: str`, `rel: str`, `exclude_files: set[str]`, `max_file_bytes: int`
- 交出：`dict` with keys `"key"` (one of `"files"`, `"excluded"`, `"unsupported"`, `"unreadable"`, `"skip"`) and `"item"` (a record dict, or `None` for `"skip"`)
- 要做的事：
  1. `name = rel.rsplit("/", 1)[-1]`; if `name in exclude_files` → `return {"key": "excluded", "item": {"path": rel, "rule": "excluded_file"}}`.
  2. `full = os.path.join(repo_path, *rel.split("/"))`.
  3. `size, err = _safe_size(full)`; if `size < 0` → `return {"key": "unreadable", "item": {"path": rel, "error": err}}`.
  4. If `size > max_file_bytes` → `return {"key": "excluded", "item": {"path": rel, "rule": "max_file_bytes"}}`.
  5. `kind, extra = _classify(rel)`; if `kind in ("skip", "unsupported")` → `return {"key": kind, "item": extra}`.
  6. `text, rerr = _read_text(full)`; if `text is None` → `return {"key": "unreadable", "item": {"path": rel, "error": rerr}}`.
  7. `return {"key": "files", "item": {"path": rel, "kind": kind, "text": text}}`.
- 例子：
  - `_file_record("/repo", "app.py", set(), 512000)` → `{"key": "files", "item": {"path": "app.py", "kind": "python", "text": "x = 1\n"}}`.
  - `_file_record("/repo", ".zhiyienv.json", {".zhiyienv.json"}, 512000)` → `{"key": "excluded", "item": {"path": ".zhiyienv.json", "rule": "excluded_file"}}`.
  - `_file_record("/repo", "big.py", set(), 4)` (file is 10 bytes) → `{"key": "excluded", "item": {"path": "big.py", "rule": "max_file_bytes"}}`.
  - `_file_record("/repo", "README", set(), 512000)` with `classify_unsupported_file("README") is None` → `{"key": "skip", "item": None}`.

### _walk_collect
- 拿到：`repo_path: str`, `exclude_dirs: set[str]`, `exclude_files: set[str]`, `max_file_bytes: int`
- 交出：`dict` with the 5 result lists (`files`, `scanned`, `excluded`, `unsupported`, `unreadable`), each in `_walk_files` sorted order
- 要做的事：
  1. `result = {"files": [], "scanned": [], "excluded": [], "unsupported": [], "unreadable": []}`.
  2. `for rel in _walk_files(repo_path):`
     a. `rule = _dir_exclusion_rule(rel, exclude_dirs)`; if `rule is not None` → `result["excluded"].append({"path": rel, "rule": rule})`; `continue`.
     b. `rec = _file_record(repo_path, rel, exclude_files, max_file_bytes)`.
     c. If `rec["key"] == "skip"` → `continue`.
     d. `result[rec["key"]].append(rec["item"])`.
     e. If `rec["key"] == "files"` → `result["scanned"].append(rec["item"]["path"])`.
  3. `return result`.
- 例子：
  - repo with `node_modules/x.js` + `app.py` + `build/` dir → `"excluded": [{"path": "node_modules/x.js", "rule": "excluded_dir"}]`, `"files": [{"path": "app.py", "kind": "python", "text": ...}]`, `"scanned": ["app.py"]`.

### walk_repo
- 拿到：`repo_path: str`, `exclude_dirs: list[str] | None = None`, `exclude_files: list[str] | None = None`, `max_file_bytes: int = 512000`
- 交出：`dict` with exactly the keys `"files"`, `"scanned"`, `"excluded"`, `"unsupported"`, `"unreadable"` (each a list)
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. If `not os.path.isdir(base)` → `raise ValueError("repo_path is not an existing directory: " + base)`.
  3. If `type(max_file_bytes) is not int` or `max_file_bytes <= 0` → `raise ValueError("max_file_bytes must be a positive int")`.
  4. `dirs = {".git", "node_modules", ".venv", "venv", "target", "dist", "build", "__pycache__", ".next", ".mypy_cache", ".pytest_cache", ".ruff_cache", "vendor", "coverage", ".tox"} | set(exclude_dirs or [])`.
  5. `files = {".zhiyienv.json", "zhiyienv.decisions.json", "zhiyienv.toml"} | set(exclude_files or [])`.
  6. `return _walk_collect(base, dirs, files, max_file_bytes)` (do NOT re-implement the loop here).
- 例子：
  - `walk_repo("/repo")` where `/repo` holds `.env` = `"A=1\n"`, `app.py` = `"x = 1\n"`, `.zhiyienv.json`, `node_modules/x.js` returns
    `{"files": [{"path": ".env", "kind": "env_file", "text": "A=1\n"}, {"path": "app.py", "kind": "python", "text": "x = 1\n"}],
      "scanned": [".env", "app.py"],
      "excluded": [{"path": ".zhiyienv.json", "rule": "excluded_file"}, {"path": "node_modules/x.js", "rule": "excluded_dir"}],
      "unsupported": [], "unreadable": []}`.
  - `walk_repo("")` → `ValueError("repo_path must be a non-empty string")`.
  - `walk_repo(None)` → `ValueError("repo_path must be a non-empty string")`.
  - `walk_repo("/nope")` → `ValueError("repo_path is not an existing directory: /nope")`.
  - `walk_repo("/repo", max_file_bytes=0)` → `ValueError("max_file_bytes must be a positive int")`.
  - `walk_repo("/repo", max_file_bytes=True)` → `ValueError("max_file_bytes must be a positive int")`.

### _default_config
- 拿到：無
- 交出：`dict` with exactly `{"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}` (a fresh object on every call)
- 要做的事：
  1. `return {"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}` (build the lists/dict inline — never reuse module-level mutable defaults).
- 例子：
  - `_default_config()` → `{"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}`.

### _normalize_config
- 拿到：`table: object` (the raw `[zhiyienv]` TOML table or `{}`)
- 交出：`dict` with all 6 config keys, normalized & validated
- 要做的事：
  1. If `not isinstance(table, dict)` → `raise ValueError("zhiyienv table must be a table")`.
  2. `out = _default_config()`.
  3. `out["exclude_dirs"] = normalize_str_list(table.get("exclude_dirs", []), "exclude_dirs")`.
  4. `out["exclude_files"] = normalize_str_list(table.get("exclude_files", []), "exclude_files")`.
  5. `extra = normalize_str_list(table.get("extra_external", []), "extra_external")`; call `_validate_extra_external(extra)`; `out["extra_external"] = extra`.
  6. `owners = table.get("service_owners")`; if `owners is None` → `owners = {}`; if `not is_str_map(owners)` → `raise ValueError("service_owners must be a map of strings to strings")`; call `_validate_service_owners(owners)`; `out["service_owners"] = dict(owners)`.
  7. `rb = table.get("reconcile_boundaries")`; `out["reconcile_boundaries"] = None if rb is None else normalize_str_list(rb, "reconcile_boundaries")`.
  8. `mode = table.get("mode", "service")`; if `mode not in ("service", "cli", "library")` → `raise ValueError("mode must be 'service', 'cli', or 'library'")`; `out["mode"] = mode`.
  9. `return out`.
- 例子：
  - `_normalize_config({})` → `{"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}`.
  - `_normalize_config({"exclude_dirs": ["tmp"], "reconcile_boundaries": ["runtime"], "mode": "cli"})` → `{"exclude_dirs": ["tmp"], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": ["runtime"], "mode": "cli"}`.
  - `_normalize_config([])` → `ValueError("zhiyienv table must be a table")`.
  - `_normalize_config({"service_owners": ["a"]})` → `ValueError("service_owners must be a map of strings to strings")`.
  - `_normalize_config({"mode": "bogus"})` → `ValueError("mode must be 'service', 'cli', or 'library'")`.

### load_config
- 拿到：`repo_path: str`
- 交出：`dict` (normalized config, 6 keys including `mode`)
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. `path = os.path.join(base, "zhiyienv.toml")`; if `not os.path.isfile(path)` → `return _default_config()`.
  3. `try:` open `path` in `"r"` with `encoding="utf-8"` and read into `raw`; `except (OSError, UnicodeError) as exc:` → `raise ValueError("cannot read zhiyienv.toml: " + str(exc))`.
  4. `try: data = tomllib.loads(raw)`; `except tomllib.TOMLDecodeError as exc:` → `raise ValueError("invalid zhiyienv.toml: " + str(exc))`.
  5. `return _normalize_config(data.get("zhiyienv", {}))`.
- 例子：
  - repo without `zhiyienv.toml` → `{"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}`.
  - `zhiyienv.toml` = `"[zhiyienv]\nexclude_dirs = [\"tmp\"]\n"` → `{"exclude_dirs": ["tmp"], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}`.
  - `zhiyienv.toml` = `"[zhiyienv\n"` → `ValueError("invalid zhiyienv.toml: ...")`.
  - `load_config("")` → `ValueError("repo_path must be a non-empty string")`.

### _read_json
- 拿到：`path: str`, `label: str` (file name used in error messages, e.g. `".zhiyienv.json"`)
- 交出：`object` (parsed JSON value); raises `ValueError` on read/parse failure
- 要做的事：
  1. `try:` open `path` in `"r"` with `encoding="utf-8"` and read into `raw`; `except (OSError, UnicodeError) as exc:` → `raise ValueError("cannot read " + label + ": " + str(exc))`.
  2. `try: return json.loads(raw)`; `except json.JSONDecodeError as exc:` → `raise ValueError("invalid JSON in " + label + ": " + str(exc))`.
- 例子：
  - file content `"[]"` → `[]`.
  - file content `"{"` with label `".zhiyienv.json"` → `ValueError("invalid JSON in .zhiyienv.json: ...")`.

### _write_json
- 拿到：`path: str`, `data: object`, `label: str`
- 交出：`None`
- 要做的事：
  1. `text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"`.
  2. `try:` open `path` in `"w"` with `encoding="utf-8"` and write `text`; `except OSError as exc:` → `raise ValueError("cannot write " + label + ": " + str(exc))`.
- 例子：
  - `_write_json("/tmp/r/a.json", [], "a.json")` → file content is exactly `"[]\n"`.
  - `_write_json("/tmp/r/a.json", {"a": 1}, "a.json")` → file content is exactly `"{\n  \"a\": 1\n}\n"`.

### _validate_decision
- 拿到：`item: object`
- 交出：`dict` (the normalized decision returned by `make_decision`)
- 要做的事：
  1. If `not isinstance(item, dict)` → `raise ValueError("decision must be an object")`.
  2. `return make_decision(item.get("finding_id"), item.get("fingerprint"), item.get("status"), item.get("reason"), item.get("target_boundary"))` (sibling helper does all field validation — do not re-implement).
- 例子：
  - `_validate_decision({"finding_id": "f1", "fingerprint": "abc123abc123", "status": "accepted", "reason": "ok"})` → the dict returned by `make_decision("f1", "abc123abc123", "accepted", "ok", None)`.
  - `_validate_decision("nope")` → `ValueError("decision must be an object")` (from this function).
  - `_validate_decision({})` → `ValueError` raised by `make_decision` (missing/invalid fields).

### load_decisions
- 拿到：`repo_path: str`
- 交出：`list[dict]` (each item passed through `_validate_decision`, with keys `finding_id`, `fingerprint`, `status`, `reason`, `target_boundary`)
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. `path = os.path.join(base, "zhiyienv.decisions.json")`; if `not os.path.isfile(path)` → `return []`.
  3. `data = _read_json(path, "zhiyienv.decisions.json")`.
  4. If `not isinstance(data, list)` → `raise ValueError("zhiyienv.decisions.json must contain a list")`.
  5. `return [_validate_decision(item) for item in data]`.
- 例子：
  - missing file → `[]`.
  - file content `"[]"` → `[]`.
  - file content `"{}"` → `ValueError("zhiyienv.decisions.json must contain a list")`.
  - file content `'[{"finding_id": "f1", "fingerprint": "abc123abc123", "status": "accepted", "reason": "ok"}]'` → `[make_decision("f1", "abc123abc123", "accepted", "ok", None)]`.

### save_decisions
- 拿到：`repo_path: str`, `decisions: list[dict]`
- 交出：`str` — the written path, exactly `os.path.join(repo_path, "zhiyienv.decisions.json")`
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. If `not isinstance(decisions, list)` → `raise ValueError("decisions must be a list")`.
  3. `cleaned = [_validate_decision(d) for d in decisions]` (validates via `make_decision`; raises `ValueError` on bad item).
  4. `path = os.path.join(base, "zhiyienv.decisions.json")`.
  5. `_write_json(path, cleaned, "zhiyienv.decisions.json")`.
  6. `return path`.
- 例子：
  - `save_decisions("/tmp/r", [])` → returns `"/tmp/r/zhiyienv.decisions.json"`, file content exactly `"[]\n"`.
  - `save_decisions("/tmp/r", "x")` → `ValueError("decisions must be a list")`.
  - `save_decisions("", [])` → `ValueError("repo_path must be a non-empty string")`.

### load_baseline
- 拿到：`repo_path: str`
- 交出：`dict | None`
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. `path = os.path.join(base, ".zhiyienv.json")`; if `not os.path.isfile(path)` → `return None`.
  3. `data = _read_json(path, ".zhiyienv.json")`.
  4. If `not isinstance(data, dict)` → `raise ValueError(".zhiyienv.json must contain an object")`.
  5. `return data`.
- 例子：
  - missing file → `None`.
  - file content `'{"vars": {}}'` → `{"vars": {}}`.
  - file content `"[]"` → `ValueError(".zhiyienv.json must contain an object")`.
  - file content `"{"` → `ValueError("invalid JSON in .zhiyienv.json: ...")`.

### save_baseline
- 拿到：`repo_path: str`, `baseline: dict`
- 交出：`str` — the written path, exactly `os.path.join(repo_path, ".zhiyienv.json")`
- 要做的事：
  1. `base = _require_nonempty_path(repo_path)`.
  2. If `not isinstance(baseline, dict)` → `raise ValueError("baseline must be a dict")`.
  3. `path = os.path.join(base, ".zhiyienv.json")`.
  4. `_write_json(path, baseline, ".zhiyienv.json")`.
  5. `return path`.
- 例子：
  - `save_baseline("/tmp/r", {})` → returns `"/tmp/r/.zhiyienv.json"`, file content exactly `"{}\n"`.
  - `save_baseline("/tmp/r", [])` → `ValueError("baseline must be a dict")`.
  - `save_baseline(None, {})` → `ValueError("repo_path must be a non-empty string")`.

## Requirement Coverage
- 1: walk_repo, _walk_collect, _walk_files, _dir_exclusion_rule, _file_record, _file_kind, _special_name_kind, _classify, _safe_size, _read_text, _require_nonempty_path
- 2: load_config, _normalize_config, _default_config, _require_nonempty_path
- 3: load_decisions, save_decisions, _validate_decision, _read_json, _write_json, _require_nonempty_path
- 4: load_baseline, save_baseline, _read_json, _write_json, _require_nonempty_path

Traceability detail (each clause → where it is implemented):
- 1 signature/defaults → `walk_repo` step 4–6; 1 `ValueError` cases → `walk_repo` steps 1–3 + `_require_nonempty_path`; 1 built-in dirs → `walk_repo` step 4; 1 self-output files → `walk_repo` step 5; 1 sorted walk → `_walk_files` step 3; 1 dir/file exclusion records → `_dir_exclusion_rule` + `_file_record` step 1; 1 `max_file_bytes` rule → `_file_record` step 4; 1 kind classification → `_file_kind` / `_special_name_kind` / `_classify`; 1 unsupported delegation → `_classify` step 2–4; 1 read + unreadable → `_safe_size` / `_read_text` / `_file_record` steps 3 & 6; 1 output shape → `_walk_collect` step 1–3.
- 2 validation of `repo_path` → `load_config` step 1; 2 missing file → default dict → `load_config` step 2 + `_default_config`; 2 `tomllib.loads` + invalid TOML error → `load_config` steps 3–4; 2 `[zhiyienv]` table + field validation/normalization → `_normalize_config` steps 1–8.
- 3 `load_decisions` missing → `[]` → step 2; malformed/not-list `ValueError` → `_read_json` + `load_decisions` steps 3–4; per-item validation via `make_decision` → `_validate_decision`; `save_decisions` validation + pretty JSON + trailing newline + returned path → `save_decisions` steps 2–6 + `_write_json`.
- 4 `load_baseline` missing → `None` → step 2; malformed/not-dict `ValueError` → `load_baseline` steps 3–4; `save_baseline` type check + pretty JSON + trailing newline + returned path → `save_baseline` steps 2–5 + `_write_json`.
