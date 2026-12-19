"""Thin Layer 3 read-only filesystem walker and coverage builder (zero business logic)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from zhiyienv.core.rules_core import (
    COMPOSE_FILENAMES,
    SUPPORTED_CODE_EXTS,
    classify_unsupported_path,
    detect_legacy_root_files,
    is_excluded_dir,
)
from zhiyienv.core.schema_core import MAX_WALKED_ENTRIES


def _classify_supported_kind(norm_rel: str, name: str) -> str | None:
    lower = name.lower()
    if name == ".env" or name.startswith(".env."):
        return "dotenv"
    if lower == "dockerfile" or lower.startswith("dockerfile.") or lower.endswith(".dockerfile"):
        return "dockerfile"
    if name in COMPOSE_FILENAMES:
        return "compose"
    ext = f".{name.rsplit('.', 1)[-1].lower()}" if "." in name else ""
    if norm_rel.startswith(".github/workflows/") and ext in {".yml", ".yaml"}:
        return "gha"
    if ext == ".py":
        return "python"
    if ext == ".rs":
        return "rust"
    if ext in SUPPORTED_CODE_EXTS:
        return "js_ts"
    return None


def _read_text_file(abs_path: Path, max_file_bytes: int) -> tuple[str | None, str | None]:
    try:
        size = abs_path.stat().st_size
    except OSError as exc:
        return None, f"stat_error: {exc}"
    if size > max_file_bytes:
        return None, f"exceeds_max_file_bytes:{size}>{max_file_bytes}"
    try:
        raw = abs_path.read_bytes()
    except OSError as exc:
        return None, f"read_error: {exc}"
    if b"\x00" in raw:
        return None, "binary_file"
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "non_utf8_file"


def walk_repository(
    repo_root: str | Path,
    extra_excludes: list[str] | tuple[str, ...] = (),
    max_file_bytes: int = 2 * 1024 * 1024,
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    try:
        root_entries = sorted(os.listdir(root))
    except OSError as exc:
        return {"ok": False, "exit_code": 3, "error": f"Cannot list repository root: {exc}"}
    legacy = detect_legacy_root_files(root_entries)
    if legacy:
        return {
            "ok": False,
            "exit_code": 2,
            "error": f"Legacy root file(s) found (migrate to .zhiyienv/decisions.json): {', '.join(legacy)}",
        }
    scanned: list[dict[str, Any]] = []
    excluded: list[str] = []
    unsupported: list[dict[str, str]] = []
    unreadable: list[dict[str, str]] = []
    total_entries = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        filenames.sort()
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        kept_dirs: list[str] = []
        for d in dirnames:
            rel_d = d if rel_dir == "." else f"{rel_dir}/{d}"
            if is_excluded_dir(d, extra_excludes):
                excluded.append(rel_d)
                total_entries += 1
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fn in filenames:
            total_entries += 1
            if total_entries > MAX_WALKED_ENTRIES:
                return {"ok": False, "exit_code": 2, "error": f"Exceeded MAX_WALKED_ENTRIES ({MAX_WALKED_ENTRIES})"}
            rel_f = fn if rel_dir == "." else f"{rel_dir}/{fn}"
            kind = _classify_supported_kind(rel_f, fn)
            if kind is None:
                reason = classify_unsupported_path(rel_f)
                if reason is not None:
                    unsupported.append({"item": rel_f, "reason": reason})
                else:
                    excluded.append(rel_f)
                continue
            text, err = _read_text_file(Path(dirpath) / fn, max_file_bytes)
            if err is not None:
                unreadable.append({"item": rel_f, "reason": err})
            else:
                scanned.append({"file_path": rel_f, "kind": kind, "content": text})
    return {
        "ok": True,
        "exit_code": 0,
        "scanned_files": scanned,
        "coverage": {
            "scanned": [f["file_path"] for f in scanned],
            "excluded_dirs_files": excluded,
            "unsupported": unsupported,
            "parse_error": [],
            "unreadable": unreadable,
            "total_walked_entries": total_entries,
        },
    }
