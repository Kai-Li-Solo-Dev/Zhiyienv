# cli Design

## Overview
Top-level CLI orchestration for `zhiyienv`. Parses argv, walks the repo, dispatches to per-kind readers, reconciles, formats text/JSON, and executes the five subcommands (`check`, `inventory`, `scan`, `decide`, `clear`). All functions are pure JSON-in/JSON-out except `main` which touches `sys.stdout`/`sys.stderr`.

## Shared constants (in `import.txt`)
- `SUBCOMMANDS = ("check", "inventory", "scan", "decide", "clear")`
- `VALID_STATUSES = ("accepted", "ignored_optional", "external", "assigned_boundary")`

## Requirement Coverage

| # | Requirement (spec.md) | Primary function | Supporting functions |
|---|---|---|---|
| 1 | Argument parsing (`parse_argv`) | `parse_argv` | `_validate_argv`, `_parse_flags`, `_parse_simple`, `_parse_decide`, `_parse_clear`, `_make_result` |
| 2 | Repository analysis pipeline (`analyze_repo`) | `analyze_repo` | `_scan_file`, `_scan_code_file`, `_scan_config_file`, `_current_vars`, `_summarize` |
| 3 | Human-readable & JSON formatting (`format_report`) | `format_report` | `_format_json`, `_format_text` |
| 4 | Command execution (`run_cli`, `main`) | `run_cli`, `main` | `_dispatch`, `_run_check`, `_run_inventory`, `_run_scan`, `_run_decide`, `_run_clear` |

## Functions

### _validate_argv
- 拿到：`argv: object`
- 交出：`None`（出錯丟 `ValueError`）
- 要做的事：若 `argv` 不是 `list` 則丟 `ValueError("argv must be a list")`；若 `argv` 為空則丟 `ValueError("argv must not be empty")`；用 `for a in argv` 逐一檢查 `isinstance(a, str)`，任一非字串丟 `ValueError("argv must contain only strings")`；若 `argv[0] not in SUBCOMMANDS` 丟 `ValueError(f"unknown subcommand: {argv[0]}")`；否則回傳 `None`。
- 例子：`_validate_argv(["check", "repo"])` → `None`；`_validate_argv([])` → 丟 `ValueError("argv must not be empty")`；`_validate_argv(["bogus"])` → 丟 `ValueError("unknown subcommand: bogus")`。

### _parse_flags
- 拿到：`args: list[str]`、`value_flags: set[str]`（例如 `{"--status", "--reason", "--boundary"}`）
- 交出：`tuple[list[str], dict]` — `(positionals, flags)`，`flags` 的 key 去掉 `--` 前綴（`"json"`、`"status"`、`"reason"`、`"boundary"`）
- 要做的事：初始化 `positionals = []`、`flags = {}`、`i = 0`；`while i < len(args)` 迴圈：令 `a = args[i]`；若 `a == "--json"` 則 `flags["json"] = True`、`i += 1`；否則若 `a in value_flags` 則若 `i + 1 >= len(args)` 丟 `ValueError(f"{a} requires a value")`，否則 `flags[a[2:]] = args[i + 1]`、`i += 2`；否則若 `a.startswith("--")` 丟 `ValueError(f"unknown flag: {a}")`；否則 `positionals.append(a)`、`i += 1`；迴圈結束回傳 `(positionals, flags)`。
- 例子：`_parse_flags(["repo", "--json"], set())` → `(["repo"], {"json": True})`；`_parse_flags(["repo", "--status", "accepted"], {"--status"})` → `(["repo"], {"status": "accepted"})`；`_parse_flags(["--bogus"], set())` → 丟 `ValueError("unknown flag: --bogus")`。

### _make_result
- 拿到：`command: str`、`repo: str`、`as_json: bool`、`finding_id: str | None = None`、`status: str | None = None`、`reason: str | None = None`、`target_boundary: str | None = None`、`mode: str | None = None`
- 交出：`dict` — 固定 8 個 key：`command`、`repo`、`json`、`finding_id`、`status`、`reason`、`target_boundary`、`mode`
- 要做的事：回傳 `{"command": command, "repo": repo, "json": as_json, "finding_id": finding_id, "status": status, "reason": reason, "target_boundary": target_boundary, "mode": mode}`。
- 例子：`_make_result("check", "r", False)` → `{"command": "check", "repo": "r", "json": False, "finding_id": None, "status": None, "reason": None, "target_boundary": None, "mode": None}`。

### _parse_simple
- 拿到：`cmd: str`（`"check"`/`"inventory"`/`"scan"`）、`rest: list[str]`
- 交出：`dict`（同 `_make_result` 的 8-key 形狀：`command`、`repo`、`json`、`finding_id`、`status`、`reason`、`target_boundary`、`mode`）
- 要做的事：呼叫 `pos, flags = _parse_flags(rest, {"--mode"})`；若 `len(pos) != 1` 丟 `ValueError(f"{cmd} requires exactly one <repo> argument")`；令 `mode = flags.get("mode")`；若 `mode is not None and mode not in ("service", "cli", "library")` 丟 `ValueError(f"invalid mode: {mode}")`；回傳 `_make_result(cmd, pos[0], flags.get("json", False), mode=mode)`。
- 例子：`_parse_simple("check", ["repo"])` → `{"command": "check", "repo": "repo", "json": False, "finding_id": None, "status": None, "reason": None, "target_boundary": None, "mode": None}`；`_parse_simple("check", ["repo", "--mode", "cli"])` → `{"command": "check", "repo": "repo", "json": False, "finding_id": None, "status": None, "reason": None, "target_boundary": None, "mode": "cli"}`；`_parse_simple("check", [])` → 丟 `ValueError("check requires exactly one <repo> argument")`。

### _parse_decide
- 拿到：`rest: list[str]`
- 交出：`dict`（同 `_make_result` 的 8-key 形狀：`command`、`repo`、`json`、`finding_id`、`status`、`reason`、`target_boundary`、`mode`）
- 要做的事：呼叫 `pos, flags = _parse_flags(rest, {"--status", "--reason", "--boundary"})`；若 `len(pos) != 2` 丟 `ValueError("decide requires <repo> and <finding_id>")`；若 `"status" not in flags` 丟 `ValueError("decide requires --status")`；若 `"reason" not in flags` 丟 `ValueError("decide requires --reason")`；若 `flags["status"] not in VALID_STATUSES` 丟 `ValueError(f"invalid status: {flags['status']}")`；回傳 `_make_result("decide", pos[0], flags.get("json", False), finding_id=pos[1], status=flags["status"], reason=flags["reason"], target_boundary=flags.get("boundary"))`。
- 例子：`_parse_decide(["r", "f1", "--status", "accepted", "--reason", "ok"])` → `{"command": "decide", "repo": "r", "json": False, "finding_id": "f1", "status": "accepted", "reason": "ok", "target_boundary": None, "mode": None}`；`_parse_decide(["r", "f1"])` → 丟 `ValueError("decide requires --status")`。

### _parse_clear
- 拿到：`rest: list[str]`
- 交出：`dict`（同 `_make_result` 的 8-key 形狀：`command`、`repo`、`json`、`finding_id`、`status`、`reason`、`target_boundary`、`mode`）
- 要做的事：呼叫 `pos, flags = _parse_flags(rest, set())`；若 `len(pos) != 2` 丟 `ValueError("clear requires <repo> and <finding_id>")`；回傳 `_make_result("clear", pos[0], flags.get("json", False), finding_id=pos[1])`。
- 例子：`_parse_clear(["r", "f1"])` → `{"command": "clear", "repo": "r", "json": False, "finding_id": "f1", "status": None, "reason": None, "target_boundary": None, "mode": None}`；`_parse_clear(["r"])` → 丟 `ValueError("clear requires <repo> and <finding_id>")`。

### parse_argv
- 拿到：`argv: list[str]`
- 交出：`dict`（8-key 形狀：`command`、`repo`、`json`、`finding_id`、`status`、`reason`、`target_boundary`、`mode`）
- 要做的事：呼叫 `_validate_argv(argv)`；令 `cmd = argv[0]`、`rest = argv[1:]`；若 `cmd in ("check", "inventory", "scan")` 回傳 `_parse_simple(cmd, rest)`；若 `cmd == "decide"` 回傳 `_parse_decide(rest)`；否則回傳 `_parse_clear(rest)`。
- 例子：`parse_argv(["check", "repo"])` → `{"command": "check", "repo": "repo", "json": False, "finding_id": None, "status": None, "reason": None, "target_boundary": None}`；`parse_argv(["decide", "r", "f1", "--status", "ignored_optional", "--reason", "x", "--json"])` → `{"command": "decide", "repo": "r", "json": True, "finding_id": "f1", "status": "ignored_optional", "reason": "x", "target_boundary": None}`。

### _scan_code_file
- 拿到：`kind: str`、`path: str`、`text: str`、`base: str`、`extra: list[str] | None`
- 交出：`dict | None` — 對應 reader 的回傳 dict（含 `facts`/`undecided`/`partial_parse`），或 `None` 表示非 code kind
- 要做的事：若 `kind == "python"` 回傳 `scan_python(path, text, base, extra)`；若 `kind == "js_ts"` 回傳 `scan_js_ts(path, text, base, extra)`；若 `kind == "rust"` 回傳 `scan_rust(path, text, base, extra)`；否則回傳 `None`。
- 例子：`_scan_code_file("python", "a.py", "", "app_runtime", None)` → `scan_python(...)` 的結果；`_scan_code_file("env_file", "a.env", "", "app_runtime", None)` → `None`。

### _scan_config_file
- 拿到：`kind: str`、`path: str`、`text: str`、`repo_name: str`、`cfg: dict`
- 交出：`dict | None` — 對應 reader 的回傳 dict（含 `facts`、`undecided`、`partial_parse`），或 `None` 表示非 config kind
- 要做的事：令 `extra = cfg["extra_external"]`；若 `kind == "env_file"` 回傳 `scan_env_file(path, text, extra)`；若 `kind == "dockerfile"` 回傳 `scan_dockerfile(path, text, extra)`；若 `kind == "compose"` 回傳 `scan_compose(path, text, repo_name, cfg["service_owners"], extra)`；若 `kind == "ci"` 回傳 `scan_ci(path, text, extra)`；否則回傳 `None`。
- 例子：`_scan_config_file("env_file", "a.env", "", "r", {"extra_external": None, "service_owners": None})` → `scan_env_file(...)` 的結果；`_scan_config_file("python", "a.py", "", "r", {...})` → `None`。

### _scan_file
- 拿到：`f: dict`（含 `kind`、`path`、`text`）、`repo_name: str`、`cfg: dict`
- 交出：`dict` — 至少含 `facts`、`undecided`、`partial_parse` 三個 key（缺的補空 list）
- 要做的事：令 `kind = f["kind"]`、`path = f["path"]`、`text = f["text"]`；令 `base = "test" if is_test_path(path) else "app_runtime"`；令 `result = _scan_code_file(kind, path, text, base, cfg["extra_external"])`；若 `result is None` 則令 `result = _scan_config_file(kind, path, text, repo_name, cfg)`；若 `result is None` 回傳 `{"facts": [], "undecided": [], "partial_parse": []}`；否則回傳 `result`。
- 例子：`_scan_file({"kind": "python", "path": "tests/a.py", "text": ""}, "r", cfg)` → `scan_python("tests/a.py", "", "test", ...)` 的結果；`_scan_file({"kind": "unknown", "path": "x", "text": ""}, "r", cfg)` → `{"facts": [], "undecided": [], "partial_parse": []}`。

### _current_vars
- 拿到：`facts: list[dict]`
- 交出：`dict[str, list[str]]` — 每個 boundary 對應排序後的唯一 var 清單（與 `core_reconcile.diff_inventories` 約定一致）
- 要做的事：初始化 `result = {}`；`for f in facts` 迴圈：令 `var = f["var"]`、`b = f["boundary"]`，`result.setdefault(b, set()).add(var)`；回傳 `{k: sorted(v) for k, v in result.items()}`。
- 例子：`_current_vars([{"var": "A", "boundary": "app_runtime"}, {"var": "A", "boundary": "test"}, {"var": "B", "boundary": "app_runtime"}])` → `{"app_runtime": ["A", "B"], "test": ["A"]}`；`_current_vars([])` → `{}`。

### _summarize
- 拿到：`verdicts: list[dict]`
- 交出：`dict` — 固定 5 個 key：`aligned`、`drift`、`undecided`、`decided`、`stale_decisions`（皆為 int）
- 要做的事：初始化 `counts = {"aligned": 0, "drift": 0, "undecided": 0, "decided": 0, "stale_decisions": 0}`；`for v in verdicts` 迴圈：令 `vd, d = v.get("verdict"), v.get("decision")`；令 `st = d.get("state") if isinstance(d, dict) else None`；`counts["decided"] += int(isinstance(d, dict))`；`counts["stale_decisions"] += int(st == "stale")`；`counts["aligned"] += int(vd == "aligned")`；`counts["undecided"] += int((vd, st == "active") == ("undecided", False))`；`counts["drift"] += int((vd not in ("aligned", "undecided"), st == "active") == (True, False))`；回傳 `counts`。
- 例子：`_summarize([])` → `{"aligned": 0, "drift": 0, "undecided": 0, "decided": 0, "stale_decisions": 0}`；`_summarize([{"verdict": "aligned"}, {"verdict": "drift", "decision": {"state": "stale"}}])` → `{"aligned": 1, "drift": 1, "undecided": 0, "decided": 1, "stale_decisions": 1}`；`_summarize([{"verdict": "drift", "decision": {"state": "active"}}])` → `{"aligned": 0, "drift": 0, "undecided": 0, "decided": 1, "stale_decisions": 0}`；`_summarize([{"verdict": "undecided"}])` → `{"aligned": 0, "drift": 0, "undecided": 1, "decided": 0, "stale_decisions": 0}`。

### analyze_repo
- 拿到：`repo_path: str`、`mode: str | None = None`
- 交出：`dict` — 固定 11 個 key：`repo`、`mode`、`verdicts`、`undecided`、`coverage`、`summary`、`exit_code`、`stale_decisions`、`third_party_consumed`、`baseline_diff`、`vars`
- 要做的事：令 `cfg = load_config(repo_path)`、`eff_mode = cfg["mode"] if mode is None else mode`、`walk = walk_repo(repo_path, exclude_dirs=cfg["exclude_dirs"], exclude_files=cfg["exclude_files"])`、`repo_name = next(filter(None, (os.path.basename(os.path.abspath(repo_path)), "repo")))`；初始化 `facts, undecideds, partial_parse, third_party = [], [], [], []`；`for f in walk["files"]` 迴圈：令 `r = _scan_file(f, repo_name, cfg)`，`facts.extend(r.get("facts", []))`、`undecideds.extend(r.get("undecided", []))`、`partial_parse.extend(r.get("partial_parse", []))`、`third_party.extend(r.get("third_party_consumed", []))`；令 `unsup = list(map(lambda it: _enrich_fp(repo_path, it), walk["unsupported"]))`；令 `coverage = make_coverage(walk["scanned"], walk["excluded"], unsup, partial_parse, walk["unreadable"], len(undecideds))`；令 `decisions, baseline = load_decisions(repo_path), load_baseline(repo_path)`；令 `verdicts = reconcile(facts, undecideds, coverage, decisions=decisions, mismatch_rules=default_mismatch_rules(), reconcile_boundaries=cfg["reconcile_boundaries"], mode=eff_mode)`；令 `current_vars, summary = _current_vars(facts), _summarize(verdicts)`；令 `baseline_diff = diff_inventories(baseline.get("vars", {}), current_vars) if baseline is not None else None`；回傳單行 dict `{"repo": repo_name, "mode": eff_mode, "verdicts": verdicts, "undecided": undecideds, "coverage": coverage, "summary": summary, "exit_code": compute_exit_code(verdicts, coverage), "stale_decisions": summary["stale_decisions"], "third_party_consumed": sorted(set(third_party)), "baseline_diff": baseline_diff, "vars": current_vars}`。
- 例子：`analyze_repo("/tmp/r", None)` → `{"repo": "r", "mode": "service", "verdicts": [...], "undecided": [], "coverage": {...}, "summary": {...}, "exit_code": 0, "stale_decisions": 0, "third_party_consumed": [], "baseline_diff": None, "vars": {...}}`。

### _format_json
- 拿到：`report: dict`
- 交出：`str`
- 要做的事：回傳 `json.dumps(report, indent=2, sort_keys=True) + "\n"`。
- 例子：`_format_json({"a": 1})` → `'{\n  "a": 1\n}\n'`。

### _format_text
- 拿到：`report: dict`
- 交出：`str`
- 要做的事：精簡寫在 22 行內：令 `mode, s = next(filter(None, (report.get("mode"), "service"))), report["summary"]`、`lines = [f"zhiyienv: {report['repo']} (mode={mode}, exit {report['exit_code']})", f"aligned={s['aligned']} drift={s['drift']} undecided={s['undecided']} decided={s['decided']} stale_decisions={s['stale_decisions']}"]`、`na = list(filter(lambda v: v.get("verdict") != "aligned", report["verdicts"]))`；`for v in na[:MAX_TEXT_ITEMS]` 迴圈：令 `fid, var, d = v.get("finding_id", "?"), v.get("var"), v.get("decision")`、`vtag, rtag = {True: f" ({var}@{v.get('boundary', '?')})", False: ""}[isinstance(var, str)], {True: " (required)", False: " (optional)"}.get(v.get("required"), "")`、`dtag = "".join(map(lambda x: f" [decided:{x.get('status', '?')}/{x.get('state', '?')}]", filter(lambda x: isinstance(x, dict), (d,))))`、`loc = "".join(map(lambda e: f" {e['file']}:{e['line']}", filter(lambda e: ("file" in e, (var is None, fid == f"blind_spot::{e.get('file')}") != (True, True)) == (True, True), v.get("evidence", [])[:1])))`、`detail = next(filter(None, (v.get("detail"), v.get("reason"))), "")`、`dtail = {True: f" — {detail}", False: ""}[bool(detail)]`，`lines.append(f"[{v.get('verdict', '?')}] {fid}{vtag}{rtag}{dtag}{loc}{dtail}")`；若 `len(na) > MAX_TEXT_ITEMS` 則 `lines.append(f"... and {len(na) - MAX_TEXT_ITEMS} more (use --json to see all)")`；令 `n = len(list(filter(lambda v: (v.get("verdict"), v.get("required"), isinstance(v.get("decision"), dict) and v["decision"].get("state") == "active") == ("missing_declaration", False, False), na)))`；若 `(mode, n > 0) == ("service", True)` 則 `lines.append(f"hint: {n} optional read(s) (with defaults) flagged under mode=service (use --mode cli for CLI/library repos, or decide --status ignored_optional)")`；若 `report["exit_code"] != 0` 則令 `parts = list(map(lambda kv: f"{s[kv[0]]} {kv[1]}", filter(lambda kv: bool(s[kv[0]]), (("drift", "drift"), ("undecided", "undecided"), ("stale_decisions", "stale_decision(s)")))))`，`lines.append("exit 1 caused by: " + next(filter(None, (", ".join(parts), "unresolved blind spots"))))`；回傳 `"\n".join(lines) + "\n"`。
- 例子：`_format_text({"repo": "r", "exit_code": 0, "summary": {"aligned": 1, "drift": 0, "undecided": 0, "decided": 0, "stale_decisions": 0}, "verdicts": [{"verdict": "aligned"}], "coverage": {}})` → `"zhiyienv: r (mode=service, exit 0)\naligned=1 drift=0 undecided=0 decided=0 stale_decisions=0\n"`；`_format_text({"repo": "r", "mode": "service", "exit_code": 1, "summary": {"aligned": 0, "drift": 1, "undecided": 0, "decided": 0, "stale_decisions": 0}, "verdicts": [{"verdict": "missing_declaration", "finding_id": "f1", "var": "A", "boundary": "app_runtime", "required": False, "evidence": [{"file": "a.py", "line": 3}], "detail": "no declaration"}], "coverage": {}})` → `"zhiyienv: r (mode=service, exit 1)\naligned=0 drift=1 undecided=0 decided=0 stale_decisions=0\n[missing_declaration] f1 (A@app_runtime) (optional) a.py:3 — no declaration\nhint: 1 optional read(s) (with defaults) flagged under mode=service (use --mode cli for CLI/library repos, or decide --status ignored_optional)\nexit 1 caused by: 1 drift\n"`。

### format_report
- 拿到：`report: dict`、`as_json: bool = False`
- 交出：`str`
- 要做的事：若 `as_json` 為 truthy 回傳 `_format_json(report)`；否則回傳 `_format_text(report)`。
- 例子：`format_report({"a": 1}, True)` → `'{\n  "a": 1\n}\n'`；`format_report(report, False)` → 文字報表。

### _run_check
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `report = analyze_repo(parsed["repo"], parsed.get("mode"))`；令 `out = format_report(report, parsed["json"])`；回傳 `{"exit_code": report["exit_code"], "stdout": out, "stderr": ""}`。
- 例子：`_run_check({"repo": "r", "json": False})` → `{"exit_code": 0, "stdout": "zhiyienv: r (exit 0)\n...", "stderr": ""}`。

### _run_inventory
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `report = analyze_repo(parsed["repo"], parsed.get("mode"))`；令 `out = format_report(report, parsed["json"])`；回傳 `{"exit_code": 0, "stdout": out, "stderr": ""}`。
- 例子：`_run_inventory({"repo": "r", "json": True})` → `{"exit_code": 0, "stdout": '{\n  "repo": "r", ...\n}\n', "stderr": ""}`。

### _run_scan
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `report = analyze_repo(parsed["repo"], parsed.get("mode"))`；令 `save_baseline(parsed["repo"], {"vars": report["vars"]})`；若 `parsed["json"]` 則 `out = json.dumps({"saved": True, "vars": report["vars"]}, indent=2, sort_keys=True) + "\n"`；否則 `out = f"zhiyienv: saved baseline for {report['repo']} ({len(report['vars'])} vars)\n"`；回傳 `{"exit_code": 0, "stdout": out, "stderr": ""}`。
- 例子：`_run_scan({"repo": "r", "json": False})` → `{"exit_code": 0, "stdout": "zhiyienv: saved baseline for r (3 vars)\n", "stderr": ""}`。

### _run_decide
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `report = analyze_repo(parsed["repo"], parsed.get("mode"))`、`fid = parsed["finding_id"]`、`match = {v.get("finding_id"): v for v in report["verdicts"]}.get(fid)`；若 `match is None` 回傳 `{"exit_code": 2, "stdout": "", "stderr": f"finding not found: {fid}\n"}`；令 `fp = verdict_fingerprint(fid, match.get("evidence", []))`、`dec = make_decision(fid, fp, parsed["status"], parsed["reason"], parsed.get("target_boundary"))`；令 `decisions = [d for d in load_decisions(parsed["repo"]) if d.get("finding_id") != fid] + [dec]`；呼叫 `save_decisions(parsed["repo"], decisions)`；令 `out = json.dumps(dec, indent=2, sort_keys=True) + "\n" if parsed["json"] else f"zhiyienv: decided {fid} as {parsed['status']}\n"`；回傳 `{"exit_code": 0, "stdout": out, "stderr": ""}`。
- 例子：`_run_decide({"repo": "r", "finding_id": "f1", "status": "accepted", "reason": "ok", "target_boundary": None, "json": False})` → `{"exit_code": 0, "stdout": "zhiyienv: decided f1 as accepted\n", "stderr": ""}`。

### _run_clear
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `fid = parsed["finding_id"]`；令 `decisions = [d for d in load_decisions(parsed["repo"]) if d.get("finding_id") != fid]`；令 `save_decisions(parsed["repo"], decisions)`；若 `parsed["json"]` 則 `out = json.dumps({"cleared": fid}, indent=2, sort_keys=True) + "\n"`；否則 `out = f"zhiyienv: cleared {fid}\n"`；回傳 `{"exit_code": 0, "stdout": out, "stderr": ""}`。
- 例子：`_run_clear({"repo": "r", "finding_id": "f1", "json": False})` → `{"exit_code": 0, "stdout": "zhiyienv: cleared f1\n", "stderr": ""}`。

### _dispatch
- 拿到：`parsed: dict`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：令 `cmd = parsed["command"]`；若 `cmd == "check"` 回傳 `_run_check(parsed)`；若 `cmd == "inventory"` 回傳 `_run_inventory(parsed)`；若 `cmd == "scan"` 回傳 `_run_scan(parsed)`；若 `cmd == "decide"` 回傳 `_run_decide(parsed)`；否則回傳 `_run_clear(parsed)`。
- 例子：`_dispatch({"command": "check", "repo": "r", "json": False})` → `_run_check(...)` 的結果。

### run_cli
- 拿到：`argv: list[str]`
- 交出：`dict` — `{"exit_code": int, "stdout": str, "stderr": str}`
- 要做的事：`try`：令 `parsed = parse_argv(argv)`；回傳 `_dispatch(parsed)`；`except ValueError as exc`：回傳 `{"exit_code": 2, "stdout": "", "stderr": str(exc) + "\n"}`。
- 例子：`run_cli(["check", "r"])` → `{"exit_code": 0, "stdout": "zhiyienv: r (exit 0)\n...", "stderr": ""}`；`run_cli([])` → `{"exit_code": 2, "stdout": "", "stderr": "argv must not be empty\n"}`。

### main
- 拿到：`argv: list[str] | None = None`
- 交出：`int`
- 要做的事：令 `result = run_cli(sys.argv[1:] if argv is None else argv)`；若 `result["stdout"]` 則 `sys.stdout.write(result["stdout"])`；若 `result["stderr"]` 則 `sys.stderr.write(result["stderr"])`；回傳 `result["exit_code"]`。
- 例子：`main(["check", "r"])` → `0`（並寫 stdout）；`main([])` → `2`（並寫 stderr）。

## Requirement Coverage
- 1: parse_argv, _validate_argv, _parse_flags, _make_result, _parse_simple, _parse_decide, _parse_clear
- 2: analyze_repo, _scan_code_file, _scan_config_file, _scan_file, _current_vars, _summarize
- 3: format_report, _format_json, _format_text
- 4: run_cli, main, _run_check, _run_inventory, _run_scan, _run_decide, _run_clear, _dispatch
