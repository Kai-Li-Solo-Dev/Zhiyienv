# store Specification

## Goal
Thin I/O persistence and repository file-walker unit for `zhiyienv` (Python stdlib `os`, `json`, `pathlib`, `tomllib` + `model` + `rules_default`). Handles deterministic repo walking with explicit `Coverage` tracking (scanned, excluded, unsupported, unreadable), self-output exclusion (`.zhiyienv.json`, `zhiyienv.decisions.json`), optional `zhiyienv.toml` config loading, `zhiyienv.decisions.json` human decision ledger read/write, and `.zhiyienv.json` baseline read/write.

## Requirements
1. **File classification & repo walker (`walk_repo`)**:
   - Signature: `walk_repo(repo_path: str, exclude_dirs: list[str] | None = None, exclude_files: list[str] | None = None, max_file_bytes: int = 512000) -> dict`.
   - Raise `ValueError` if `repo_path` is not a non-empty `str` or is not an existing directory, or `max_file_bytes` is not a positive `int` (not `bool`).
   - Built-in excluded dirs: `.git`, `node_modules`, `.venv`, `venv`, `target`, `dist`, `build`, `__pycache__`, `.next`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `vendor`, `coverage`, `.tox` (extended by `exclude_dirs`).
   - Built-in self-output exclusions (NEVER scan inputs): `.zhiyienv.json`, `zhiyienv.decisions.json`, `zhiyienv.toml` (extended by `exclude_files`).
   - For every encountered file (sorted deterministically by POSIX relative path):
     - If excluded by dir/file rule → append `{"path": rel, "rule": rule_name}` to `excluded`.
     - Else if size > `max_file_bytes` → append `{"path": rel, "rule": "max_file_bytes"}` to `excluded`.
     - Else classify kind:
       - `.py` → `"python"`
       - `.js`/`.ts`/`.jsx`/`.tsx`/`.mjs`/`.cjs` → `"js_ts"`
       - `.rs` → `"rust"`
       - `.env` or `.env.*` → `"env_file"`
       - `Dockerfile`, `Dockerfile.*`, `*.dockerfile` (case-insensitive) → `"dockerfile"`
       - `*compose*.yml` / `*compose*.yaml` (case-insensitive) → `"compose"`
       - `.github/workflows/*.yml` / `.yaml` → `"ci"`
       - Else check `classify_unsupported_file(rel)`: if non-`None`, append `{"path": rel, "rule": rule}` to `unsupported`; else skip (not an env/code file).
     - For supported files, read UTF-8 text; on `OSError` / `UnicodeError`, append `{"path": rel, "error": str(exc)}` to `unreadable`; otherwise append `{"path": rel, "kind": kind, "text": text}` to `files` and `rel` to `scanned`.
   - Return `{"files": list[dict], "scanned": list[str], "excluded": list[dict], "unsupported": list[dict], "unreadable": list[dict]}`.

2. **Optional config loader (`load_config`)**:
   - Signature: `load_config(repo_path: str) -> dict`.
   - Raise `ValueError` if `repo_path` is not a non-empty `str`.
   - If `<repo_path>/zhiyienv.toml` does not exist, return default config dict: `{"exclude_dirs": [], "exclude_files": [], "extra_external": [], "service_owners": {}, "reconcile_boundaries": None, "mode": "service"}`.
   - If it exists, parse with `tomllib.loads` (raise `ValueError` on invalid TOML), read `[zhiyienv]` table (if present), and validate all fields (including `mode` in `("service", "cli", "library")`, defaulting to `"service"`), returning the normalized dict.

3. **Human Decision Ledger persistence (`load_decisions`, `save_decisions`)**:
   - `load_decisions(repo_path: str) -> list[dict]`: if `<repo_path>/zhiyienv.decisions.json` does not exist, return `[]`. Otherwise parse JSON (raise `ValueError` if malformed or not a `list`), validate each item via `make_decision(...)`, and return the list.
   - `save_decisions(repo_path: str, decisions: list[dict]) -> str`: validate each decision via `make_decision(...)`, write pretty JSON (`indent=2`, trailing newline) to `<repo_path>/zhiyienv.decisions.json`, and return the written file path string.

4. **Baseline store persistence (`load_baseline`, `save_baseline`)**:
   - `load_baseline(repo_path: str) -> dict | None`: if `<repo_path>/.zhiyienv.json` does not exist, return `None`. Otherwise parse JSON (raise `ValueError` if malformed or not a `dict`) and return it.
   - `save_baseline(repo_path: str, baseline: dict) -> str`: raise `ValueError` if `not isinstance(baseline, dict)`. Write pretty JSON (`indent=2`, trailing newline) to `<repo_path>/.zhiyienv.json`, and return the written file path string.

## Scope & Boundaries
- Thin I/O shell only: filesystem reading/writing using Python stdlib (`os`, `json`, `pathlib`, `tomllib`). No network calls, no subprocesses.
- Depends ONLY on `model` and `rules_default`.
