"""Thin Layer 3 CLI for Zhiyienv v2.0.0 (100% read-only on check/inventory)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from zhiyienv import __version__
from zhiyienv.adapters.decide_store_adapter import (
    load_config,
    load_decisions_readonly,
    load_trace_file,
    write_decision_interactive,
)
from zhiyienv.adapters.walk_adapter import walk_repository
from zhiyienv.core.execution_graph_core import build_execution_graph
from zhiyienv.core.ledger_reconcile_core import (
    parse_trace_bundle,
    reconcile_env_graph,
    validate_decision_records,
)
from zhiyienv.core.report_core import (
    build_error_envelope,
    build_fact_envelope,
    render_inventory,
    render_text_report,
)
from zhiyienv.core.rules_core import ALLOWED_MODES
from zhiyienv.core.schema_core import EXIT_GATE_BLOCK, EXIT_OK, EXIT_SYSTEM_ERROR, EXIT_USAGE_ERROR
from zhiyienv.readers.compose_dockerfile_reader_core import extract_compose, extract_dockerfile
from zhiyienv.readers.dotenv_reader_core import extract_dotenv
from zhiyienv.readers.gha_reader_core import extract_gha_workflow
from zhiyienv.readers.js_ts_reader_core import extract_js_ts_env
from zhiyienv.readers.python_reader_core import extract_python_env
from zhiyienv.readers.rust_reader_core import extract_rust_env


def _emit(payload: dict[str, Any], as_json: bool, text: str | None = None) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(text if text is not None else json.dumps(payload, indent=2, ensure_ascii=False))


def _emit_error(exit_code: int, message: str, as_json: bool, item: str = "cli") -> int:
    code_str = "EXIT_USAGE_ERROR" if exit_code == EXIT_USAGE_ERROR else "EXIT_SYSTEM_ERROR"
    env = build_error_envelope(code_str, message, item=item)
    _emit(env, as_json, render_text_report(env, "error", True))
    return exit_code


def _extract_all(scanned_files: list[dict[str, Any]], config: dict[str, Any], coverage: dict[str, Any]) -> dict[str, Any]:
    consumers: list[dict] = []
    providers: list[dict] = []
    launch_edges: list[dict] = []
    blind_spots: list[dict] = []
    checked: list[str] = []
    for entry in scanned_files:
        fp, kind, content = entry["file_path"], entry["kind"], entry["content"]
        if kind == "python":
            res = extract_python_env(fp, content, config["wrapper_calls"], config["spawn_boundaries"])
            if res.get("parse_error"):
                coverage["parse_error"].append({"item": fp, "reason": res["parse_error"]})
                continue
        elif kind == "js_ts":
            res = extract_js_ts_env(fp, content)
        elif kind == "rust":
            res = extract_rust_env(fp, content)
        elif kind == "dotenv":
            res = extract_dotenv(fp, content)
        elif kind == "dockerfile":
            res = extract_dockerfile(fp, content)
        elif kind == "compose":
            res = extract_compose(fp, content)
        else:
            res = extract_gha_workflow(fp, content)
        checked.append(fp)
        consumers.extend(res["consumers"])
        providers.extend(res["providers"])
        launch_edges.extend(res["launch_edges"])
        blind_spots.extend(res["blind_spots"])
    return {
        "checked": checked,
        "consumers": consumers,
        "providers": providers,
        "launch_edges": launch_edges,
        "blind_spots": blind_spots,
    }


def _collect_unchecked(coverage: dict[str, Any]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for bucket in ("unsupported", "parse_error", "unreadable"):
        items.extend(coverage.get(bucket, []))
    return items


def _run_check(args: argparse.Namespace) -> int:
    repo = Path(args.path).resolve()
    config, err, code = load_config(repo)
    if err or config is None:
        return _emit_error(code, err or "Invalid config", args.json, "zhiyienv.toml")
    mode = args.mode or config.get("mode") or "service"
    if mode not in ALLOWED_MODES:
        return _emit_error(EXIT_USAGE_ERROR, f"Unsupported mode '{mode}'", args.json)
    walked = walk_repository(repo, config["exclude_dirs"], config["max_file_bytes"])
    if not walked["ok"]:
        return _emit_error(walked["exit_code"], walked["error"], args.json, "walk")
    extracted = _extract_all(walked["scanned_files"], config, walked["coverage"])
    raw_decs, dec_err, dec_code = load_decisions_readonly(repo)
    if dec_err or raw_decs is None:
        return _emit_error(dec_code, dec_err or "Invalid decisions", args.json, ".zhiyienv/decisions.json")
    valid_decs, dec_errs = validate_decision_records(raw_decs)
    if dec_errs:
        return _emit_error(EXIT_SYSTEM_ERROR, "; ".join(dec_errs), args.json, ".zhiyienv/decisions.json")
    runtime_consumers: list[dict] = []
    unchecked = _collect_unchecked(walked["coverage"])
    if args.trace:
        raw_trace, t_err, t_code = load_trace_file(args.trace)
        if t_err or raw_trace is None:
            return _emit_error(t_code, t_err or "Invalid trace", args.json, args.trace)
        parsed_t = parse_trace_bundle(raw_trace, config["strict_third_party_env"])
        if parsed_t["trace_errors"]:
            return _emit_error(EXIT_USAGE_ERROR, "; ".join(parsed_t["trace_errors"]), args.json, args.trace)
        runtime_consumers = parsed_t["runtime_consumers"]
        unchecked.append({"item": f"trace:{Path(args.trace).name}", "reason": "residual_taint_checked=false"})
    graph = build_execution_graph(
        extracted["consumers"], extracted["providers"], extracted["launch_edges"],
        extracted["checked"], config["spawn_boundaries"],
    )
    reconciled = reconcile_env_graph(
        extracted["consumers"], extracted["providers"], extracted["blind_spots"],
        graph, valid_decs, mode=mode, strict_test_env=config["strict_test_env"],
        runtime_consumers=runtime_consumers,
    )
    envelope = build_fact_envelope(extracted["checked"], unchecked, reconciled["verdicts"], extracted["blind_spots"])
    _emit(envelope, args.json, render_text_report(envelope, mode, reconciled["has_blocking"]))
    return EXIT_GATE_BLOCK if reconciled["has_blocking"] else EXIT_OK


def _run_inventory(args: argparse.Namespace) -> int:
    repo = Path(args.path).resolve()
    config, err, code = load_config(repo)
    if err or config is None:
        return _emit_error(code, err or "Invalid config", args.json, "zhiyienv.toml")
    walked = walk_repository(repo, config["exclude_dirs"], config["max_file_bytes"])
    if not walked["ok"]:
        return _emit_error(walked["exit_code"], walked["error"], args.json, "walk")
    extracted = _extract_all(walked["scanned_files"], config, walked["coverage"])
    inv = render_inventory(
        extracted["consumers"], extracted["providers"],
        extracted["launch_edges"], extracted["blind_spots"],
    )
    env = build_fact_envelope(extracted["checked"], _collect_unchecked(walked["coverage"]), [], [])
    if args.json:
        _emit(inv, True)
    else:
        _emit(inv, False, render_text_report(env, "inventory", False))
    return EXIT_OK


def _run_decide(args: argparse.Namespace) -> int:
    ok, msg, code = write_decision_interactive(
        Path(args.path).resolve(), args.fact_id, args.expr_hash or "",
        args.status or "", args.reason or "", args.approver or "human",
        revoke=args.revoke,
    )
    if not ok:
        return _emit_error(code, msg, args.json, ".zhiyienv/decisions.json")
    _emit({"ok": True, "message": msg}, args.json, msg)
    return EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="zhiyienv", description="Execution-graph-aware env contract checker")
    parser.add_argument("--version", action="version", version=f"zhiyienv {__version__}")
    sub = parser.add_subparsers(dest="command")
    p_chk = sub.add_parser("check", help="Read-only env contract check")
    p_chk.add_argument("path", nargs="?", default=".")
    p_chk.add_argument("--mode", choices=["service", "cli"], default=None)
    p_chk.add_argument("--trace", default=None)
    p_chk.add_argument("--json", action="store_true")
    p_inv = sub.add_parser("inventory", help="Read-only non-blocking env inventory")
    p_inv.add_argument("path", nargs="?", default=".")
    p_inv.add_argument("--json", action="store_true")
    p_dec = sub.add_parser("decide", help="Record or revoke a human decision (TTY required)")
    p_dec.add_argument("fact_id")
    p_dec.add_argument("--path", default=".")
    p_dec.add_argument("--expr-hash", default="")
    p_dec.add_argument("--status", default="")
    p_dec.add_argument("--reason", default="")
    p_dec.add_argument("--approver", default="human")
    p_dec.add_argument("--revoke", action="store_true")
    p_dec.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        return _run_check(args)
    if args.command == "inventory":
        return _run_inventory(args)
    if args.command == "decide":
        return _run_decide(args)
    parser.print_help()
    return EXIT_USAGE_ERROR


if __name__ == "__main__":
    sys.exit(main())
