import hashlib
import json
import os
import sys
from model import make_decision, make_coverage
from rules_default import is_test_path, default_mismatch_rules
from reader_python import scan_python
from reader_js_ts import scan_js_ts
from reader_rust import scan_rust
from reader_config import scan_env_file, scan_dockerfile, scan_compose, scan_ci
from core_reconcile import verdict_fingerprint, reconcile, compute_exit_code, diff_inventories
from store import walk_repo, load_config, load_decisions, save_decisions, load_baseline, save_baseline

SUBCOMMANDS = ("check", "inventory", "scan", "decide", "clear")
VALID_STATUSES = ("accepted", "ignored_optional", "external", "assigned_boundary")
MAX_TEXT_ITEMS = 20


def _enrich_fp(repo_path, item):
    p = os.path.join(repo_path, *item["path"].split("/"))
    try:
        with open(p, "rb") as fh:
            fp = hashlib.sha256(fh.read()).hexdigest()[:12]
        return {**item, "fingerprint": fp}
    except OSError:
        return dict(item)


def _validate_argv(argv):
    if not isinstance(argv, list):
        raise ValueError("argv must be a list")
    if not argv:
        raise ValueError("argv must not be empty")
    for a in argv:
        if not isinstance(a, str):
            raise ValueError("argv must contain only strings")
    if argv[0] not in SUBCOMMANDS:
        raise ValueError(f"unknown subcommand: {argv[0]}")
    return None


def _parse_flags(args, value_flags):
    positionals = []
    flags = {}
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--json":
            flags["json"] = True
            i += 1
        elif a in value_flags:
            if i + 1 >= len(args):
                raise ValueError(f"{a} requires a value")
            flags[a[2:]] = args[i + 1]
            i += 2
        elif a.startswith("--"):
            raise ValueError(f"unknown flag: {a}")
        else:
            positionals.append(a)
            i += 1
    return positionals, flags


def _make_result(command, repo, as_json, finding_id=None, status=None, reason=None, target_boundary=None, mode=None):
    return {
        "command": command,
        "repo": repo,
        "json": as_json,
        "finding_id": finding_id,
        "status": status,
        "reason": reason,
        "target_boundary": target_boundary,
        "mode": mode,
    }


def _parse_simple(cmd, rest):
    pos, flags = _parse_flags(rest, {"--mode"})
    if len(pos) != 1:
        raise ValueError(f"{cmd} requires exactly one <repo> argument")
    mode = flags.get("mode")
    if mode is not None and mode not in ("service", "cli", "library"):
        raise ValueError(f"invalid mode: {mode}")
    return _make_result(cmd, pos[0], flags.get("json", False), mode=mode)


def _parse_decide(rest):
    pos, flags = _parse_flags(rest, {"--status", "--reason", "--boundary"})
    if len(pos) != 2:
        raise ValueError("decide requires <repo> and <finding_id>")
    if "status" not in flags:
        raise ValueError("decide requires --status")
    if "reason" not in flags:
        raise ValueError("decide requires --reason")
    if flags["status"] not in VALID_STATUSES:
        raise ValueError(f"invalid status: {flags['status']}")
    return _make_result(
        "decide",
        pos[0],
        flags.get("json", False),
        finding_id=pos[1],
        status=flags["status"],
        reason=flags["reason"],
        target_boundary=flags.get("boundary"),
    )


def _parse_clear(rest):
    pos, flags = _parse_flags(rest, set())
    if len(pos) != 2:
        raise ValueError("clear requires <repo> and <finding_id>")
    return _make_result("clear", pos[0], flags.get("json", False), finding_id=pos[1])


def parse_argv(argv):
    _validate_argv(argv)
    cmd = argv[0]
    rest = argv[1:]
    if cmd in ("check", "inventory", "scan"):
        return _parse_simple(cmd, rest)
    if cmd == "decide":
        return _parse_decide(rest)
    return _parse_clear(rest)


def _scan_code_file(kind, path, text, base, extra):
    if kind == "python":
        return scan_python(path, text, base, extra)
    if kind == "js_ts":
        return scan_js_ts(path, text, base, extra)
    if kind == "rust":
        return scan_rust(path, text, base, extra)
    return None


def _scan_config_file(kind, path, text, repo_name, cfg):
    extra = cfg["extra_external"]
    if kind == "env_file":
        return scan_env_file(path, text, extra)
    if kind == "dockerfile":
        return scan_dockerfile(path, text, extra)
    if kind == "compose":
        return scan_compose(path, text, repo_name, cfg["service_owners"], extra)
    if kind == "ci":
        return scan_ci(path, text, extra)
    return None


def _scan_file(f, repo_name, cfg):
    kind = f["kind"]
    path = f["path"]
    text = f["text"]
    base = "test" if is_test_path(path) else "app_runtime"
    result = _scan_code_file(kind, path, text, base, cfg["extra_external"])
    if result is None:
        result = _scan_config_file(kind, path, text, repo_name, cfg)
    if result is None:
        return {"facts": [], "undecided": [], "partial_parse": []}
    return result


def _current_vars(facts):
    result = {}
    for f in facts:
        var = f["var"]
        b = f["boundary"]
        result.setdefault(b, set()).add(var)
    return {k: sorted(v) for k, v in result.items()}


def _summarize(verdicts):
    counts = {"aligned": 0, "drift": 0, "undecided": 0, "decided": 0, "stale_decisions": 0}
    for v in verdicts:
        vd, d = v.get("verdict"), v.get("decision")
        st = d.get("state") if isinstance(d, dict) else None
        counts["decided"] += int(isinstance(d, dict))
        counts["stale_decisions"] += int(st == "stale")
        counts["aligned"] += int(vd == "aligned")
        counts["undecided"] += int((vd, st == "active") == ("undecided", False))
        counts["drift"] += int((vd not in ("aligned", "undecided"), st == "active") == (True, False))
    return counts


def analyze_repo(repo_path, mode=None):
    cfg = load_config(repo_path)
    eff_mode = cfg["mode"] if mode is None else mode
    walk = walk_repo(repo_path, exclude_dirs=cfg["exclude_dirs"], exclude_files=cfg["exclude_files"])
    repo_name = next(filter(None, (os.path.basename(os.path.abspath(repo_path)), "repo")))
    facts, undecideds, partial_parse, third_party = [], [], [], []
    for f in walk["files"]:
        r = _scan_file(f, repo_name, cfg)
        facts.extend(r.get("facts", []))
        undecideds.extend(r.get("undecided", []))
        partial_parse.extend(r.get("partial_parse", []))
        third_party.extend(r.get("third_party_consumed", []))
    unsup = list(map(lambda it: _enrich_fp(repo_path, it), walk["unsupported"]))
    coverage = make_coverage(walk["scanned"], walk["excluded"], unsup, partial_parse, walk["unreadable"], len(undecideds))
    decisions, baseline = load_decisions(repo_path), load_baseline(repo_path)
    verdicts = reconcile(facts, undecideds, coverage, decisions=decisions, mismatch_rules=default_mismatch_rules(), reconcile_boundaries=cfg["reconcile_boundaries"], mode=eff_mode)
    current_vars, summary = _current_vars(facts), _summarize(verdicts)
    baseline_diff = diff_inventories(baseline.get("vars", {}), current_vars) if baseline is not None else None
    return {"repo": repo_name, "mode": eff_mode, "verdicts": verdicts, "undecided": undecideds, "coverage": coverage, "summary": summary, "exit_code": compute_exit_code(verdicts, coverage), "stale_decisions": summary["stale_decisions"], "third_party_consumed": sorted(set(third_party)), "baseline_diff": baseline_diff, "vars": current_vars}


def _format_json(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def _format_text(report):
    mode, s = next(filter(None, (report.get("mode"), "service"))), report["summary"]
    lines = [f"zhiyienv: {report['repo']} (mode={mode}, exit {report['exit_code']})", f"aligned={s['aligned']} drift={s['drift']} undecided={s['undecided']} decided={s['decided']} stale_decisions={s['stale_decisions']}"]
    na = list(filter(lambda v: v.get("verdict") != "aligned", report["verdicts"]))
    for v in na[:MAX_TEXT_ITEMS]:
        fid, var, d = v.get("finding_id", "?"), v.get("var"), v.get("decision")
        vtag, rtag = {True: f" ({var}@{v.get('boundary', '?')})", False: ""}[isinstance(var, str)], {True: " (required)", False: " (optional)"}.get(v.get("required"), "")
        dtag = "".join(map(lambda x: f" [decided:{x.get('status', '?')}/{x.get('state', '?')}]", filter(lambda x: isinstance(x, dict), (d,))))
        loc = "".join(map(lambda e: f" {e['file']}:{e['line']}", filter(lambda e: ("file" in e, (var is None, fid == f"blind_spot::{e.get('file')}") != (True, True)) == (True, True), v.get("evidence", [])[:1])))
        detail = next(filter(None, (v.get("detail"), v.get("reason"))), "")
        dtail = {True: f" — {detail}", False: ""}[bool(detail)]
        lines.append(f"[{v.get('verdict', '?')}] {fid}{vtag}{rtag}{dtag}{loc}{dtail}")
    if len(na) > MAX_TEXT_ITEMS:
        lines.append(f"... and {len(na) - MAX_TEXT_ITEMS} more (use --json to see all)")
    n = len(list(filter(lambda v: (v.get("verdict"), v.get("required"), isinstance(v.get("decision"), dict) and v["decision"].get("state") == "active") == ("missing_declaration", False, False), na)))
    if (mode, n > 0) == ("service", True):
        lines.append(f"hint: {n} optional read(s) (with defaults) flagged under mode=service (use --mode cli for CLI/library repos, or decide --status ignored_optional)")
    if report["exit_code"] != 0:
        parts = list(map(lambda kv: f"{s[kv[0]]} {kv[1]}", filter(lambda kv: bool(s[kv[0]]), (("drift", "drift"), ("undecided", "undecided"), ("stale_decisions", "stale_decision(s)")))))
        lines.append("exit 1 caused by: " + next(filter(None, (", ".join(parts), "unresolved blind spots"))))
    return "\n".join(lines) + "\n"


def format_report(report, as_json=False):
    if as_json:
        return _format_json(report)
    return _format_text(report)


def _run_check(parsed):
    report = analyze_repo(parsed["repo"], parsed.get("mode"))
    out = format_report(report, parsed["json"])
    return {"exit_code": report["exit_code"], "stdout": out, "stderr": ""}


def _run_inventory(parsed):
    report = analyze_repo(parsed["repo"], parsed.get("mode"))
    out = format_report(report, parsed["json"])
    return {"exit_code": 0, "stdout": out, "stderr": ""}


def _run_scan(parsed):
    report = analyze_repo(parsed["repo"], parsed.get("mode"))
    save_baseline(parsed["repo"], {"vars": report["vars"]})
    if parsed["json"]:
        out = json.dumps({"saved": True, "vars": report["vars"]}, indent=2, sort_keys=True) + "\n"
    else:
        out = f"zhiyienv: saved baseline for {report['repo']} ({len(report['vars'])} vars)\n"
    return {"exit_code": 0, "stdout": out, "stderr": ""}


def _run_decide(parsed):
    report = analyze_repo(parsed["repo"], parsed.get("mode"))
    fid = parsed["finding_id"]
    match = {v.get("finding_id"): v for v in report["verdicts"]}.get(fid)
    if match is None:
        return {"exit_code": 2, "stdout": "", "stderr": f"finding not found: {fid}\n"}
    fp = verdict_fingerprint(fid, match.get("evidence", []))
    dec = make_decision(fid, fp, parsed["status"], parsed["reason"], parsed.get("target_boundary"))
    decisions = [d for d in load_decisions(parsed["repo"]) if d.get("finding_id") != fid] + [dec]
    save_decisions(parsed["repo"], decisions)
    out = json.dumps(dec, indent=2, sort_keys=True) + "\n" if parsed["json"] else f"zhiyienv: decided {fid} as {parsed['status']}\n"
    return {"exit_code": 0, "stdout": out, "stderr": ""}


def _run_clear(parsed):
    fid = parsed["finding_id"]
    decisions = [d for d in load_decisions(parsed["repo"]) if d.get("finding_id") != fid]
    save_decisions(parsed["repo"], decisions)
    if parsed["json"]:
        out = json.dumps({"cleared": fid}, indent=2, sort_keys=True) + "\n"
    else:
        out = f"zhiyienv: cleared {fid}\n"
    return {"exit_code": 0, "stdout": out, "stderr": ""}


def _dispatch(parsed):
    cmd = parsed["command"]
    if cmd == "check":
        return _run_check(parsed)
    if cmd == "inventory":
        return _run_inventory(parsed)
    if cmd == "scan":
        return _run_scan(parsed)
    if cmd == "decide":
        return _run_decide(parsed)
    return _run_clear(parsed)


def run_cli(argv):
    try:
        parsed = parse_argv(argv)
        return _dispatch(parsed)
    except ValueError as exc:
        return {"exit_code": 2, "stdout": "", "stderr": str(exc) + "\n"}


def main(argv=None):
    result = run_cli(sys.argv[1:] if argv is None else argv)
    if result["stdout"]:
        sys.stdout.write(result["stdout"])
    if result["stderr"]:
        sys.stderr.write(result["stderr"])
    return result["exit_code"]
