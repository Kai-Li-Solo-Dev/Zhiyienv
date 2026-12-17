"""Thin Layer 3 adapter for zhiyienv.toml, --trace JSON, and .zhiyienv/decisions.json."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tomllib
from typing import Any

from zhiyienv.core.rules_core import ALLOWED_DECISION_STATUSES, validate_config
from zhiyienv.core.schema_core import make_decision


def load_config(repo_root: str | Path) -> tuple[dict[str, Any] | None, str | None, int]:
    cfg_path = Path(repo_root) / "zhiyienv.toml"
    if not cfg_path.exists():
        return validate_config({}), None, 0
    try:
        raw = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, f"Invalid zhiyienv.toml: {exc}", 2
    try:
        return validate_config(raw), None, 0
    except ValueError as exc:
        return None, f"Invalid zhiyienv.toml: {exc}", 2


def load_trace_file(trace_path: str | Path) -> tuple[dict[str, Any] | None, str | None, int]:
    p = Path(trace_path)
    if not p.exists():
        return None, f"Trace file not found: {trace_path}", 2
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"Invalid trace JSON: {exc}", 2
    if not isinstance(data, dict):
        return None, "Trace bundle must be a JSON object", 2
    return data, None, 0


def load_decisions_readonly(repo_root: str | Path) -> tuple[list[dict[str, Any]] | None, str | None, int]:
    dec_path = Path(repo_root) / ".zhiyienv" / "decisions.json"
    if not dec_path.exists():
        return [], None, 0
    try:
        data = json.loads(dec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"Corrupted .zhiyienv/decisions.json: {exc}", 3
    if not isinstance(data, list):
        return None, "Corrupted .zhiyienv/decisions.json: must be a JSON list", 3
    return data, None, 0


def write_decision_interactive(
    repo_root: str | Path,
    fact_id: str,
    expr_hash: str,
    status: str,
    reason: str,
    approver: str,
    revoke: bool = False,
) -> tuple[bool, str, int]:
    if not sys.stdin.isatty():
        return False, "decide requires an interactive human TTY (refusing non-TTY write)", 2
    existing, err, code = load_decisions_readonly(repo_root)
    if err is not None or existing is None:
        return False, err or "Failed to load decisions", code
    dec_dir = Path(repo_root) / ".zhiyienv"
    dec_path = dec_dir / "decisions.json"
    if revoke:
        updated = [d for d in existing if d.get("fact_id") != fact_id]
        dec_dir.mkdir(parents=True, exist_ok=True)
        dec_path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
        return True, f"Revoked decision for {fact_id}", 0
    if status not in ALLOWED_DECISION_STATUSES:
        return False, f"Invalid decision status '{status}'", 2
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = make_decision(fact_id, expr_hash, status, reason, approver, created_at)
    updated = [d for d in existing if d.get("fact_id") != fact_id]
    updated.append(record)
    dec_dir.mkdir(parents=True, exist_ok=True)
    dec_path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
    return True, f"Recorded decision for {fact_id} ({status})", 0
