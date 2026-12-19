"""Layer 3 thin state & config store adapter (.zhiyienv/ and zhiyienv.toml)."""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from typing import Any


def state_dir(repo_root: str | Path) -> Path:
    return Path(repo_root).resolve() / ".zhiyienv"


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_toml_config(repo_root: str | Path) -> dict[str, Any]:
    cfg_path = Path(repo_root).resolve() / "zhiyienv.toml"
    if not cfg_path.is_file():
        return {}
    return tomllib.loads(cfg_path.read_text(encoding="utf-8"))


def save_catalog(repo_root: str | Path, catalog: dict[str, Any]) -> Path:
    path = state_dir(repo_root) / "catalog.json"
    atomic_write_json(path, catalog)
    return path


def load_catalog(repo_root: str | Path) -> dict[str, Any]:
    path = state_dir(repo_root) / "catalog.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing catalog at {path}; run 'zhiyienv check' or 'zhiyienv inventory' first")
    return json.loads(path.read_text(encoding="utf-8"))


def load_decisions_readonly(repo_root: str | Path) -> list[dict[str, Any]]:
    path = state_dir(repo_root) / "decisions.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("decisions"), list):
        return data["decisions"]
    if isinstance(data, list):
        return data
    raise ValueError("corrupted .zhiyienv/decisions.json structure")


def save_ingested_bundle(repo_root: str | Path, source_name: str, bundle: dict[str, Any]) -> Path:
    safe_name = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in source_name)
    path = state_dir(repo_root) / "ingested" / f"{safe_name}.json"
    atomic_write_json(path, bundle)
    return path


def load_ingested_bundles(repo_root: str | Path) -> list[dict[str, Any]]:
    ing_dir = state_dir(repo_root) / "ingested"
    if not ing_dir.is_dir():
        return []
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ing_dir.glob("*.json"))]


def clear_ingested_bundles(repo_root: str | Path, source_name: str | None = None) -> list[str]:
    ing_dir = state_dir(repo_root) / "ingested"
    if not ing_dir.is_dir():
        return []
    removed: list[str] = []
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in source_name) if source_name else None
    targets = [ing_dir / f"{safe}.json"] if safe else sorted(ing_dir.glob("*.json"))
    for p in targets:
        if p.is_file():
            p.unlink()
            removed.append(p.name)
    return removed
