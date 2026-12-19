"""Layer 3 thin TTY guard & sole writer of .zhiyienv/decisions.json (HD-ENV-3)."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from zhiyienv.adapters import store_adapter
from zhiyienv.core import schema_core


def require_interactive_tty() -> None:
    """Enforce HD-ENV-3 TTY speed bump (real tamper resistance is Zhiyi guard + CODEOWNERS + CI)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise PermissionError("zhiyienv decide requires an interactive TTY (HD-ENV-3)")


def resolve_approver(explicit: str | None = None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    try:
        out = subprocess.check_output(["git", "config", "user.name"], text=True, stderr=subprocess.DEVNULL).strip()
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    env_user = os.environ.get("USER", "").strip()
    if env_user:
        return env_user
    entered = input("Approver name (required): ").strip()
    if not entered:
        raise ValueError("approver must be non-empty")
    return entered


def record_decision(
    repo_root: str | Path, fact_id: str, expr_hash: str, status: str,
    reason: str, approver: str | None = None,
) -> dict[str, Any]:
    require_interactive_tty()
    who = resolve_approver(approver)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = schema_core.make_decision(
        fact_id=fact_id, expr_hash=expr_hash, status=status,
        reason=reason, approver=who, created_at=now,
    )
    existing = [d for d in store_adapter.load_decisions_readonly(repo_root) if d.get("fact_id") != fact_id]
    existing.append(entry)
    existing.sort(key=lambda d: str(d.get("fact_id", "")))
    store_adapter.atomic_write_json(store_adapter.state_dir(repo_root) / "decisions.json", {"decisions": existing})
    return entry


def revoke_decision(repo_root: str | Path, fact_id: str) -> bool:
    require_interactive_tty()
    existing = store_adapter.load_decisions_readonly(repo_root)
    kept = [d for d in existing if d.get("fact_id") != fact_id]
    if len(kept) == len(existing):
        return False
    store_adapter.atomic_write_json(store_adapter.state_dir(repo_root) / "decisions.json", {"decisions": kept})
    return True
