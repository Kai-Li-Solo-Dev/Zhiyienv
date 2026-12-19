"""Layer 3 thin repo filesystem walker adapter (<= 40 lines/fn, <= 300 lines/file)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from zhiyienv.core import rules_core, schema_core

_SUPPORTED_NAMES = ("dockerfile", ".env")
_SUPPORTED_EXTS = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".rs", ".yml", ".yaml"})


def _is_supported_file(rel_path: str) -> bool:
    base = os.path.basename(rel_path).lower()
    if base.startswith(".env") or base.startswith("dockerfile"):
        return True
    _, ext = os.path.splitext(base)
    if ext in {".yml", ".yaml"}:
        low = rel_path.lower()
        return "compose" in base or low.startswith(".github/workflows/")
    return ext in _SUPPORTED_EXTS


def _read_safe_text(full_path: Path, max_bytes: int) -> tuple[str | None, str | None]:
    try:
        size = full_path.stat().st_size
        if size > max_bytes:
            return None, f"oversized ({size} > {max_bytes})"
        raw = full_path.read_bytes()
    except OSError as exc:
        return None, str(exc)
    if b"\x00" in raw:
        return None, "binary_file"
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError as exc:
        return None, f"utf8_error: {exc}"


def _classify_file(
    root: Path, full_path: Path, rel: str, max_bytes: int,
    file_records: list[dict[str, Any]], coverage: dict[str, Any],
) -> None:
    if full_path.is_symlink():
        try:
            resolved = full_path.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError):
            coverage["unreadable"].append({"path": rel, "reason": "symlink_broken_or_escape"})
            return
    if _is_supported_file(rel):
        text, err = _read_safe_text(full_path, max_bytes)
        if err is not None:
            coverage["unreadable"].append({"path": rel, "reason": err})
        else:
            coverage["scanned"].append(rel)
            file_records.append({"path": rel, "content": text})
        return
    unsup = rules_core.classify_unsupported_path(rel)
    if unsup is not None:
        coverage["unsupported"].append({"path": rel, "rule": unsup})
    else:
        coverage["excluded_dirs_files"].append(rel)


def walk_repo(repo_root: str | Path, config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Walk repo with 1-entry directory pruning, HD-ENV-1 legacy detection, and closed 5-bucket coverage."""
    root = Path(repo_root).resolve()
    root_entries = sorted(p.name for p in root.iterdir()) if root.is_dir() else []
    legacy = rules_core.detect_legacy_root_files(root_entries)
    extra_excl = tuple(config.get("exclude_dirs", ()))
    max_bytes = int(config.get("max_file_bytes", schema_core.MAX_FILE_BYTES))
    coverage: dict[str, Any] = {
        "total_walked_entries": 0, "scanned": [], "excluded_dirs_files": [],
        "unsupported": [], "parse_error": [], "unreadable": [],
    }
    file_records: list[dict[str, Any]] = []
    for cur_dir, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs.sort()
        files.sort()
        kept_dirs: list[str] = []
        for dname in dirs:
            rel_d = Path(cur_dir, dname).relative_to(root).as_posix() + "/"
            if rules_core.is_excluded_dir(dname, extra_excl):
                coverage["excluded_dirs_files"].append(rel_d)
                coverage["total_walked_entries"] += 1
            else:
                kept_dirs.append(dname)
        dirs[:] = kept_dirs
        for fname in files:
            full = Path(cur_dir, fname)
            rel = full.relative_to(root).as_posix()
            coverage["total_walked_entries"] += 1
            if coverage["total_walked_entries"] > schema_core.MAX_WALKED_ENTRIES:
                coverage["unreadable"].append({"path": rel, "reason": "max_walked_entries_exceeded"})
                continue
            _classify_file(root, full, rel, max_bytes, file_records, coverage)
    return file_records, coverage, legacy
