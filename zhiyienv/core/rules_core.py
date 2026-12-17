from __future__ import annotations

import posixpath

from zhiyienv.core import schema_core

DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset({
    ".git",
    "node_modules",
    "__pycache__",
    ".zhiyienv",
    ".venv",
    "venv",
    "target",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
})

ALLOWED_CONFIG_KEYS: frozenset[str] = frozenset({
    "exclude_dirs",
    "max_file_bytes",
    "mode",
    "contracts",
    "zhiyienv",
})

ALLOWED_ZHIYIENV_KEYS: frozenset[str] = frozenset({
    "exclude_dirs",
    "max_file_bytes",
    "mode",
})

ALLOWED_MODES: frozenset[str] = frozenset({
    "service",
    "cli",
    "library",
})

LEGACY_ROOT_FILES: frozenset[str] = frozenset({
    "zhiyienv.decisions.json",
    ".zhiyienv.json",
})

UNSUPPORTED_EXT_RULES: dict[str, str] = {
    ".sh": "unsupported_shell",
    ".bash": "unsupported_shell",
    ".zsh": "unsupported_shell",
    ".go": "unsupported_go",
    ".tf": "unsupported_terraform",
    ".tfvars": "unsupported_terraform",
    ".hcl": "unsupported_terraform",
    ".rb": "unsupported_ruby",
    ".java": "unsupported_java",
    ".kt": "unsupported_kotlin",
    ".cs": "unsupported_csharp",
    ".php": "unsupported_php",
    ".c": "unsupported_c_cpp",
    ".cpp": "unsupported_c_cpp",
    ".h": "unsupported_c_cpp",
}


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty str")
    return value


def _normalize_rel_path(rel_path: str) -> str:
    norm = _require_non_empty_str(rel_path, "rel_path").replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _match_manifest_rule(norm_lower: str) -> str | None:
    ext = posixpath.splitext(norm_lower)[1]
    if ext not in (".yaml", ".yml"):
        return None
    dirs = set(norm_lower.split("/")[:-1])
    if "k8s" in dirs:
        return "unsupported_k8s_manifest"
    if "helm" in dirs:
        return "unsupported_helm_manifest"
    return None


def _validate_exclude_dirs(value: object) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("exclude_dirs must be a list")
    cleaned = [_require_non_empty_str(item, f"exclude_dirs[{idx}]") for idx, item in enumerate(value)]
    return sorted(set(cleaned))


def _validate_max_file_bytes(value: object) -> int:
    limit = 10 * schema_core.MAX_FILE_BYTES
    if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > limit:
        raise ValueError(f"max_file_bytes must be an int in 1..{limit}")
    return value


def _validate_mode(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or value not in ALLOWED_MODES:
        raise ValueError(f"mode must be None or one of {sorted(ALLOWED_MODES)}")
    return value


def _validate_zhiyienv_section(section: object) -> dict:
    if not isinstance(section, dict):
        raise ValueError("zhiyienv must be a dict")
    for key in section:
        if key not in ALLOWED_ZHIYIENV_KEYS:
            raise ValueError(f"unknown zhiyienv key: {key}")
    raw_max = section.get("max_file_bytes")
    max_bytes = _validate_max_file_bytes(raw_max) if "max_file_bytes" in section else None
    return {
        "exclude_dirs": _validate_exclude_dirs(section.get("exclude_dirs", [])),
        "max_file_bytes": max_bytes,
        "mode": _validate_mode(section.get("mode")),
    }


def _resolve_max_file_bytes(raw_config: dict, legacy_max: int | None) -> int:
    if "max_file_bytes" in raw_config:
        return _validate_max_file_bytes(raw_config["max_file_bytes"])
    if legacy_max is not None:
        return legacy_max
    return schema_core.MAX_FILE_BYTES


def _validate_contract_entry(kind: object, sub_table: object, contract_validators: dict | None) -> dict:
    kind_str = _require_non_empty_str(kind, "contracts key")
    if not isinstance(sub_table, dict):
        raise ValueError(f"contracts[{kind_str!r}] must be a dict")
    if contract_validators is None:
        return dict(sub_table)
    validator = contract_validators.get(kind_str)
    if not callable(validator):
        raise ValueError(f"unknown contract_kind: {kind_str}")
    return validator(dict(sub_table))


def _validate_contracts(contracts: object, contract_validators: dict | None) -> dict:
    if not isinstance(contracts, dict):
        raise ValueError("contracts must be a dict")
    if contract_validators is not None and not isinstance(contract_validators, dict):
        raise ValueError("contract_validators must be a dict or None")
    return {
        _require_non_empty_str(k, "contracts key"): _validate_contract_entry(k, v, contract_validators)
        for k, v in contracts.items()
    }


def is_excluded_dir(name: str, extra_excludes: list[str] | tuple[str, ...] = ()) -> bool:
    _require_non_empty_str(name, "name")
    if not isinstance(extra_excludes, (list, tuple)):
        raise ValueError("extra_excludes must be a list or tuple")
    return name in DEFAULT_EXCLUDE_DIRS or name in extra_excludes


def classify_unsupported_path(rel_path: str) -> str | None:
    norm_lower = _normalize_rel_path(rel_path).lower()
    manifest_rule = _match_manifest_rule(norm_lower)
    if manifest_rule is not None:
        return manifest_rule
    ext = posixpath.splitext(norm_lower)[1]
    return UNSUPPORTED_EXT_RULES.get(ext)


def validate_config(raw_config: dict, contract_validators: dict | None = None) -> dict:
    if not isinstance(raw_config, dict):
        raise ValueError("raw_config must be a dict")
    for key in raw_config:
        if key not in ALLOWED_CONFIG_KEYS:
            raise ValueError(f"unknown config key: {key}")
    legacy = _validate_zhiyienv_section(raw_config.get("zhiyienv", {}))
    top_excludes = _validate_exclude_dirs(raw_config.get("exclude_dirs", []))
    mode = _validate_mode(raw_config["mode"]) if "mode" in raw_config else legacy["mode"]
    return {
        "exclude_dirs": sorted(set(top_excludes) | set(legacy["exclude_dirs"])),
        "max_file_bytes": _resolve_max_file_bytes(raw_config, legacy["max_file_bytes"]),
        "mode": mode,
        "contracts": _validate_contracts(raw_config.get("contracts", {}), contract_validators),
    }


def is_tool_state_path(rel_path: str) -> bool:
    norm = _normalize_rel_path(rel_path)
    return norm == ".zhiyienv" or norm.startswith(".zhiyienv/")


def detect_legacy_root_files(root_entries: list[str]) -> list[str]:
    if not isinstance(root_entries, list):
        raise ValueError("root_entries must be a list")
    for idx, entry in enumerate(root_entries):
        if not isinstance(entry, str):
            raise ValueError(f"root_entries[{idx}] must be a str")
    return sorted({entry for entry in root_entries if entry in LEGACY_ROOT_FILES})
