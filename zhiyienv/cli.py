"""Layer 3 thin CLI entrypoint wiring Layer 1 plugins into pipeline_core (<= 40 lines/fn, <= 300 lines/file)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from zhiyienv.adapters import decide_guard_adapter, store_adapter, walk_adapter
from zhiyienv.core import (
    intake_receiver_core,
    pipeline_core,
    query_verify_core,
    report_render_core,
    rules_core,
    schema_core,
)
from zhiyienv.policies import env_var_policy_core, env_var_rules_core
from zhiyienv.readers import (
    docker_compose_reader_core,
    dotenv_reader_core,
    gha_reader_core,
    js_ts_reader_core,
    python_reader_core,
    rust_reader_core,
)

_JS_TS_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
_ENV_DECISION_STATUSES = tuple(sorted(env_var_rules_core.ALLOWED_DECISION_STATUSES))


def _build_extractors() -> list[dict[str, Any]]:
    def _py(path: str, content: str, cfgs: dict) -> dict:
        ec = cfgs.get("env_var", {})
        return python_reader_core.extract_python_env(
            path, content, ec.get("wrapper_calls"), ec.get("spawn_boundaries")
        )

    def _is_compose(p: str) -> bool:
        b = os.path.basename(p).lower()
        return ("compose" in b) and b.endswith((".yml", ".yaml"))

    def _is_gha(p: str) -> bool:
        low = p.lower()
        return low.startswith(".github/workflows/") and low.endswith((".yml", ".yaml"))

    return [
        {"name": "python", "match": lambda p: p.lower().endswith(".py"), "extract": _py},
        {"name": "js_ts", "match": lambda p: p.lower().endswith(_JS_TS_EXTS), "extract": lambda p, c, _: js_ts_reader_core.extract_js_ts_env(p, c)},
        {"name": "rust", "match": lambda p: p.lower().endswith(".rs"), "extract": lambda p, c, _: rust_reader_core.extract_rust_env(p, c)},
        {"name": "dotenv", "match": lambda p: os.path.basename(p).lower().startswith(".env"), "extract": lambda p, c, _: dotenv_reader_core.extract_dotenv(p, c, "app_runtime")},
        {"name": "dockerfile", "match": lambda p: os.path.basename(p).lower().startswith("dockerfile"), "extract": lambda p, c, _: docker_compose_reader_core.extract_dockerfile(p, c)},
        {"name": "compose", "match": _is_compose, "extract": lambda p, c, _: docker_compose_reader_core.extract_compose(p, c)},
        {"name": "gha", "match": _is_gha, "extract": lambda p, c, _: gha_reader_core.extract_gha_workflow(p, c)},
    ]


def _build_policies(env_cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        "env_var": {
            "validate_config": env_var_rules_core.validate_env_var_config,
            "filter_ingest_record": lambda rec, src: env_var_policy_core.filter_ingest_record(rec, src, env_cfg),
            "attach_runtime_evidence": env_var_policy_core.attach_runtime_evidence,
            "classify_verdicts": env_var_policy_core.classify_env_verdicts,
            "allowed_decision_statuses": _ENV_DECISION_STATUSES,
        }
    }


def _emit(payload: Any, as_json: bool, text: str | None = None) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write((text if text is not None else json.dumps(payload, indent=2, ensure_ascii=False)) + "\n")


def _emit_error(exit_code: int, message: str, as_json: bool) -> int:
    env = report_render_core.render_error_envelope(exit_code, message, [])
    if as_json:
        _emit(env, True)
    else:
        sys.stderr.write(f"error ({exit_code}): {message}\n")
    return exit_code


def _cmd_check_or_inventory(args: argparse.Namespace) -> int:
    raw_cfg = store_adapter.load_toml_config(args.path)
    validated = rules_core.validate_config(raw_cfg, {"env_var": env_var_rules_core.validate_env_var_config})
    file_records, coverage, legacy = walk_adapter.walk_repo(args.path, validated)
    if legacy:
        msg = f"Legacy root state file(s) detected ({', '.join(legacy)}): delete them and re-run 'zhiyienv decide' (HD-ENV-1)"
        return _emit_error(schema_core.EXIT_USAGE_ERROR, msg, args.json)
    decisions = store_adapter.load_decisions_readonly(args.path)
    bundles = store_adapter.load_ingested_bundles(args.path)
    policies = _build_policies(validated["contracts"].get("env_var", {}))
    res = pipeline_core.run_check_pipeline(
        file_records, coverage, raw_cfg, decisions, bundles,
        _build_extractors(), policies, mode=args.mode or validated.get("mode") or "service", command=args.command,
    )
    if res["catalog"] is not None:
        store_adapter.save_catalog(args.path, res["catalog"])
    _emit(res["envelope"], args.json, res["text"])
    return int(res["exit_code"])


def _cmd_query(args: argparse.Namespace) -> int:
    catalog = store_adapter.load_catalog(args.path)
    if args.command == "packs":
        data = query_verify_core.query_packs(catalog)
    elif args.command == "get":
        filters = query_verify_core.parse_filters(args.filter or [])
        data = query_verify_core.query_get(catalog, args.domain_type, filters)
    else:
        filters = query_verify_core.parse_filters(args.filter or [])
        data = query_verify_core.query_search(catalog, args.query, filters)
    _emit(data, args.json)
    return schema_core.EXIT_OK


def _cmd_ingest(args: argparse.Namespace) -> int:
    if args.clear is not None:
        target = None if args.clear == "__ALL__" else args.clear
        removed = store_adapter.clear_ingested_bundles(args.path, target)
        _emit({"cleared": removed}, args.json)
        return schema_core.EXIT_OK
    if not args.bundle:
        return _emit_error(schema_core.EXIT_USAGE_ERROR, "bundle path (or '-') is required unless --clear is set", args.json)
    raw_text = sys.stdin.read() if args.bundle == "-" else Path(args.bundle).read_text(encoding="utf-8")
    bundle = json.loads(raw_text)
    raw_cfg = store_adapter.load_toml_config(args.path)
    validated = rules_core.validate_config(raw_cfg, {"env_var": env_var_rules_core.validate_env_var_config})
    policies = _build_policies(validated["contracts"].get("env_var", {}))
    intake_receiver_core.receive_ingest_bundle(bundle, policies)
    saved = store_adapter.save_ingested_bundle(args.path, bundle["source_name"], bundle)
    _emit({"ingested": bundle["source_name"], "records": len(bundle.get("records", [])), "saved": saved.name}, args.json)
    return schema_core.EXIT_OK


def _resolve_expr_hash(repo_root: str, fact_id: str, explicit_hash: str | None) -> str:
    if explicit_hash:
        return explicit_hash
    catalog = store_adapter.load_catalog(repo_root)
    for entry in catalog.get("types", {}).values():
        for fact in entry.get("facts", []):
            if fact.get("fact_id") == fact_id and isinstance(fact.get("expr_hash"), str):
                return fact["expr_hash"]
    raise ValueError(f"fact_id {fact_id!r} not found in catalog; pass --expr-hash or run check first")


def _cmd_decide(args: argparse.Namespace) -> int:
    if args.revoke:
        removed = decide_guard_adapter.revoke_decision(args.path, args.fact_id)
        if not removed:
            return _emit_error(schema_core.EXIT_USAGE_ERROR, f"no decision found for fact_id {args.fact_id!r}", args.json)
        _emit({"revoked": args.fact_id}, args.json)
        return schema_core.EXIT_OK
    if not args.status or not args.reason:
        return _emit_error(schema_core.EXIT_USAGE_ERROR, "--status and --reason are required unless --revoke is set", args.json)
    if args.status not in _ENV_DECISION_STATUSES:
        return _emit_error(schema_core.EXIT_USAGE_ERROR, f"invalid status {args.status!r}", args.json)
    expr_hash = _resolve_expr_hash(args.path, args.fact_id, args.expr_hash)
    entry = decide_guard_adapter.record_decision(args.path, args.fact_id, expr_hash, args.status, args.reason, args.approver)
    _emit(entry, args.json)
    return schema_core.EXIT_OK


def _cmd_verify_report(args: argparse.Namespace) -> int:
    catalog = store_adapter.load_catalog(args.path)
    text = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8")
    res = query_verify_core.verify_report_citations(catalog, text)
    _emit(res, args.json)
    return schema_core.EXIT_OK if res.get("ok") else schema_core.EXIT_GATE_BLOCK


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="zhiyienv", description="Deterministic env-var & boundary contract verifier")
    p.add_argument("--version", action="version", version="zhiyienv 1.0.0")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("check", "inventory"):
        sp = sub.add_parser(name)
        sp.add_argument("path", nargs="?", default=".")
        sp.add_argument("--mode", default=None, choices=("service", "cli", "library"))
        sp.add_argument("--json", action="store_true")
    for n in ("packs",):
        sp = sub.add_parser(n); sp.add_argument("path", nargs="?", default="."); sp.add_argument("--json", action="store_true")
    sp_g = sub.add_parser("get")
    sp_g.add_argument("domain_type")
    sp_g.add_argument("path", nargs="?", default=".")
    sp_g.add_argument("--filter", action="append", default=[])
    sp_g.add_argument("--json", action="store_true")
    sp_s = sub.add_parser("search")
    sp_s.add_argument("query")
    sp_s.add_argument("path", nargs="?", default=".")
    sp_s.add_argument("--filter", action="append", default=[])
    sp_s.add_argument("--json", action="store_true")
    sp_i = sub.add_parser("ingest")
    sp_i.add_argument("bundle", nargs="?")
    sp_i.add_argument("path", nargs="?", default=".")
    sp_i.add_argument("--clear", nargs="?", const="__ALL__", default=None)
    sp_i.add_argument("--json", action="store_true")
    sp_d = sub.add_parser("decide")
    sp_d.add_argument("fact_id")
    sp_d.add_argument("path", nargs="?", default=".")
    sp_d.add_argument("--status")
    sp_d.add_argument("--reason")
    sp_d.add_argument("--expr-hash")
    sp_d.add_argument("--approver")
    sp_d.add_argument("--revoke", action="store_true")
    sp_d.add_argument("--json", action="store_true")
    sp_v = sub.add_parser("verify-report")
    sp_v.add_argument("report")
    sp_v.add_argument("path", nargs="?", default=".")
    sp_v.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in raw_argv
    try:
        args = _build_parser().parse_args(raw_argv)
        handlers = {
            "check": _cmd_check_or_inventory, "inventory": _cmd_check_or_inventory,
            "packs": _cmd_query, "get": _cmd_query, "search": _cmd_query,
            "ingest": _cmd_ingest, "decide": _cmd_decide, "verify-report": _cmd_verify_report,
        }
        return handlers[args.command](args)
    except SystemExit as exc:
        code = int(exc.code) if isinstance(exc.code, int) else schema_core.EXIT_USAGE_ERROR
        return code if code == 0 else _emit_error(schema_core.EXIT_USAGE_ERROR, "invalid CLI arguments", as_json)
    except (ValueError, FileNotFoundError, PermissionError, json.JSONDecodeError) as exc:
        return _emit_error(schema_core.EXIT_USAGE_ERROR, str(exc), as_json)
    except Exception as exc:  # noqa: BLE001
        return _emit_error(schema_core.EXIT_SYSTEM_ERROR, f"{type(exc).__name__}: {exc}", as_json)


if __name__ == "__main__":
    raise SystemExit(main())
