# cli Specification

## Goal
Top-level CLI orchestration and output formatting for `zhiyienv`. Connects `store`, all four readers (`reader_python`, `reader_js_ts`, `reader_rust`, `reader_config`), `rules_default`, and `core_reconcile` into a single deterministic CLI supporting both concise human-readable text output and structured JSON output (`--json`) for AI agents and CI pipelines.

## Requirements
1. **Argument parsing (`parse_argv`)**:
   - Signature: `parse_argv(argv: list[str]) -> dict`.
   - Raise `ValueError` if `argv` is not a `list` of `str`, or is empty, or subcommand is not one of `{"check", "inventory", "scan", "decide", "clear"}`.
   - Subcommand forms:
     - `check <repo> [--json] [--mode <service|cli|library>]`
     - `inventory <repo> [--json] [--mode <service|cli|library>]`
     - `scan <repo> [--json] [--mode <service|cli|library>]`
     - `decide <repo> <finding_id> --status <accepted|ignored_optional|external|assigned_boundary> --reason <text> [--boundary <name>] [--json]`
     - `clear <repo> <finding_id> [--json]`
   - Raise `ValueError` if required positional args (`repo`, or `finding_id` for `decide`/`clear`) or required flags (`--status`, `--reason` for `decide`) are missing, if `--mode` is not in `{"service", "cli", "library"}`, or if an unknown flag is passed.
   - Return normalized dict with keys: `command`, `repo`, `json` (`bool`), `finding_id` (`str | None`), `status` (`str | None`), `reason` (`str | None`), `target_boundary` (`str | None`), `mode` (`str | None`).

2. **Repository analysis pipeline (`analyze_repo`)**:
   - Signature: `analyze_repo(repo_path: str, mode: str | None = None) -> dict`.
   - Loads `cfg = load_config(repo_path)` and walks `walk = walk_repo(repo_path, exclude_dirs=cfg["exclude_dirs"], exclude_files=cfg["exclude_files"])`.
   - Computes `repo_name = os.path.basename(os.path.abspath(repo_path))` (fallback `"repo"` if empty).
   - Dispatches each file in `walk["files"]` by `kind`:
     - `"python"` → `scan_python(path, text, base_boundary, cfg["extra_external"])`
     - `"js_ts"` → `scan_js_ts(path, text, base_boundary, cfg["extra_external"])`
     - `"rust"` → `scan_rust(path, text, base_boundary, cfg["extra_external"])`
     - `"env_file"` → `scan_env_file(path, text, cfg["extra_external"])`
     - `"dockerfile"` → `scan_dockerfile(path, text, cfg["extra_external"])`
     - `"compose"` → `scan_compose(path, text, repo_name, cfg["service_owners"], cfg["extra_external"])`
     - `"ci"` → `scan_ci(path, text, cfg["extra_external"])`
     where `base_boundary = "test" if is_test_path(path) else "app_runtime"`.
   - Collects all `facts`, `undecideds`, `partial_parse` entries, and `third_party_consumed` vars across files.
   - Before building `coverage`, enrich each entry in `walk["unsupported"]` with a content `"fingerprint"` (`sha256` hex prefix `[:12]` of the file bytes under `repo_path`, omitting `"fingerprint"` if unreadable) so file-level blind-spot decisions go `stale` when the file content changes.
   - Builds `coverage = make_coverage(walk["scanned"], walk["excluded"], enriched_unsupported, partial_parse, walk["unreadable"], len(undecideds))`.
   - Loads `decisions = load_decisions(repo_path)` and `baseline = load_baseline(repo_path)`.
   - Resolves `eff_mode = cfg["mode"] if mode is None else mode`.
   - Runs `verdicts = reconcile(facts, undecideds, coverage, decisions=decisions, mismatch_rules=default_mismatch_rules(), reconcile_boundaries=cfg["reconcile_boundaries"], mode=eff_mode)`.
   - Computes `summary` via `_summarize(verdicts)` where `aligned` counts `verdict == "aligned"`, `decided` counts verdicts with a non-`None` decision dict, `stale_decisions` counts decisions with `state == "stale"`, and `drift` / `undecided` count ONLY unresolved non-aligned verdicts (those without an `active` decision), so `exit_code == 0` iff `drift == 0 and undecided == 0 and stale_decisions == 0`.
   - Computes `exit_code = compute_exit_code(verdicts, coverage)`.
   - Computes `baseline_diff = diff_inventories(baseline.get("vars", {}), current_vars)` if `baseline` is not `None`, else `None`, where `current_vars` maps each boundary to its sorted unique `var` names.
   - Returns dict with keys: `repo`, `mode`, `verdicts`, `undecided`, `coverage`, `summary`, `exit_code`, `stale_decisions`, `third_party_consumed`, `baseline_diff`, `vars` (`current_vars`).

3. **Human-readable & JSON formatting (`format_report`)**:
   - Signature: `format_report(report: dict, as_json: bool = False) -> str`.
   - If `as_json` is `True`: return `json.dumps(report, indent=2, sort_keys=True) + "\n"`.
   - Otherwise return concise plain text showing:
     - Header line: `zhiyienv: <repo> (mode=<mode>, exit <exit_code>)` (defaulting `mode` to `"service"` if omitted)
     - Summary line with counts of `aligned`, `drift`, `undecided`, `decided`, `stale_decisions` (where `drift` and `undecided` reflect unresolved items only)
     - Up to the first 20 non-aligned verdicts (both env-var verdicts and unified `blind_spot` verdicts):
       - For env-var verdicts (`var` is a string): `[STATUS] <finding_id> (<var>@<boundary>)[ (required)|(optional)][ [decided:<status>/<state>]][ <file>:<line>][ — <detail>]`
       - For blind-spot verdicts (`var` is `None`): `[STATUS] <finding_id>[ [decided:<status>/<state>]][ <file>:<line>][ — <detail>]`, omitting `<file>:<line>` when `<finding_id> == f"blind_spot::{file}"` so the path is not printed twice.
       - `<detail>` reads `v.get("detail") or v.get("reason", "")`.
     - If there are more than 20 non-aligned verdicts, append `... and <extra> more (use --json to see all)`.
     - Optional hint line: when `report.get("mode") == "service"` and there are `N > 0` unresolved verdicts with `verdict == "missing_declaration"` and `required is False` (without an active decision), append `hint: <N> optional read(s) (with defaults) flagged under mode=service (use --mode cli for CLI/library repos, or decide --status ignored_optional)`.
     - If `report["exit_code"] != 0`, append a final cause line `exit 1 caused by: <causes>` joining only non-zero parts among `<drift> drift`, `<undecided> undecided`, `<stale_decisions> stale_decision(s)` (or `unresolved blind spots` if all three are 0).

4. **Command execution (`run_cli`, `main`)**:
   - `run_cli(argv: list[str]) -> dict`:
     - Calls `parse_argv(argv)` (on `ValueError`, returns `{"exit_code": 2, "stdout": "", "stderr": str(exc) + "\n"}`).
     - Executes the subcommand:
       - `check`: calls `analyze_repo(repo)`, formats report, returns `exit_code = report["exit_code"]`.
       - `inventory`: calls `analyze_repo(repo)`, formats report (or vars inventory), returns `exit_code = 0`.
       - `scan`: calls `analyze_repo(repo)`, saves `{"vars": report["vars"]}` via `save_baseline(repo, ...)`, formats confirmation (JSON or text), returns `exit_code = 0`.
       - `decide`: calls `analyze_repo(repo)`, finds verdict matching `finding_id` (if not found, returns `exit_code = 2` with stderr error), computes `fp = verdict_fingerprint(finding_id, verdict.get("evidence", []))`, upserts a decision created via `make_decision(finding_id, fp, status, reason, target_boundary)` into the `list[dict]` returned by `load_decisions(repo)` (replacing any existing item with the same `finding_id`), writes via `save_decisions(repo, ...)`, returns `exit_code = 0`.
       - `clear`: loads decisions via `load_decisions(repo)`, removes any decision with matching `finding_id`, writes via `save_decisions(repo, ...)`, returns `exit_code = 0`.
     - Any `ValueError` from I/O or config returns `{"exit_code": 2, "stdout": "", "stderr": str(exc) + "\n"}`.
   - `main(argv: list[str] | None = None) -> int`: calls `run_cli(sys.argv[1:] if argv is None else argv)`, writes `stdout`/`stderr`, returns `exit_code`.

## Scope & Boundaries
- Orchestration and formatting only; no direct regex/AST scanning or reconciliation logic (delegate to readers, `store`, `rules_default`, `core_reconcile`).
- Depends on `model`, `rules_default`, `core_reconcile`, `reader_python`, `reader_js_ts`, `reader_rust`, `reader_config`, `store`, and Python stdlib (`os`, `sys`, `json`).
- Keep helper functions compact and JSON-testable (all parameters/returns JSON-serializable).
