"""Isolated loader for Zhiyienv's internal Zhiyi-built modules.

Keeps internal modules (model, cli, store, etc.) under the `zhiyienv._core`
namespace so installing or importing `zhiyienv` never collides with user modules
of the same name.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

_INTERNAL_MODULES: tuple[str, ...] = (
    "model",
    "rules_default",
    "core_reconcile",
    "reader_python",
    "reader_js_ts",
    "reader_rust",
    "reader_config",
    "store",
    "cli",
)

_CLI_MOD: ModuleType | None = None


def _core_dir() -> Path:
    pkg_dir = Path(__file__).resolve().parent
    bundled = pkg_dir / "_core"
    if (bundled / "cli.py").is_file():
        return bundled
    repo_root = pkg_dir.parent
    if (repo_root / "cli.py").is_file():
        return repo_root
    raise RuntimeError("zhiyienv internal modules not found")


def load_cli() -> ModuleType:
    global _CLI_MOD
    if _CLI_MOD is not None:
        return _CLI_MOD

    core_dir = _core_dir()
    saved = {name: sys.modules[name] for name in _INTERNAL_MODULES if name in sys.modules}
    try:
        for name in _INTERNAL_MODULES:
            sys.modules.pop(name, None)

        for name in _INTERNAL_MODULES:
            full_name = f"zhiyienv._core.{name}"
            path = core_dir / f"{name}.py"
            spec = importlib.util.spec_from_file_location(full_name, path)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load {full_name} from {path}")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[full_name] = mod
            sys.modules[name] = mod
            spec.loader.exec_module(mod)

        _CLI_MOD = sys.modules["zhiyienv._core.cli"]
        return _CLI_MOD
    finally:
        for name in _INTERNAL_MODULES:
            if name in saved:
                sys.modules[name] = saved[name]
            else:
                sys.modules.pop(name, None)
