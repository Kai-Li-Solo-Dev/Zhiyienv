from __future__ import annotations

from zhiyienv.core.schema_core import MAX_FILE_BYTES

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

ALLOWED_DECISION_STATUSES: frozenset[str] = frozenset({
    "accepted",
    "external",
    "ignored_optional",
    "assigned_boundary",
})

ALLOWED_MODES: frozenset[str] = frozenset({"service", "cli"})

KNOWN_EXTERNAL_BINARIES: frozenset[str] = frozenset({
    "gh",
    "git",
    "curl",
    "wget",
    "docker",
    "bwrap",
    "pip",
    "uv",
    "npm",
    "npx",
    "yarn",
    "pnpm",
    "cargo",
    "rustc",
    "go",
    "make",
    "cmake",
    "ssh",
    "scp",
    "rsync",
    "aws",
    "gcloud",
    "kubectl",
    "helm",
    "terraform",
    "sqlite3",
    "psql",
})

LEGACY_ROOT_FILES: frozenset[str] = frozenset({
    "zhiyienv.decisions.json",
    ".zhiyienv.json",
})

OS_BUILTIN_EXACT_KEYS: frozenset[str] = frozenset({
    "PATH",
    "HOME",
    "USER",
    "SHELL",
    "TERM",
    "TZ",
    "PWD",
    "LANG",
    "NO_COLOR",
    "FORCE_COLOR",
    "CI",
    "VIRTUAL_ENV",
    "PYTHONPATH",
    "PYTHONUNBUFFERED",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "TMPDIR",
    "TEMP",
    "TMP",
})

OS_BUILTIN_PREFIXES: tuple[str, ...] = (
    "LC_",
    "XDG_",
    "GITHUB_",
    "RUNNER_",
    "CARGO_",
    "RUSTUP_",
)

FRONTEND_BUILD_PREFIXES: tuple[str, ...] = (
    "NEXT_PUBLIC_",
    "VITE_",
    "REACT_APP_",
    "NUXT_PUBLIC_",
    "PUBLIC_",
)

KNOWN_INFRA_IMAGES: frozenset[str] = frozenset({
    "postgres",
    "redis",
    "mysql",
    "mariadb",
    "mongo",
    "nginx",
    "rabbitmq",
    "kafka",
    "minio",
    "elasticsearch",
    "mailhog",
    "localstack",
})

SUPPORTED_CODE_EXTS: frozenset[str] = frozenset({
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".mts",
    ".cts",
    ".jsx",
    ".tsx",
    ".rs",
})

COMPOSE_FILENAMES: frozenset[str] = frozenset({
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
})

UNSUPPORTED_FILENAMES: dict[str, str] = {
    "Makefile": "unsupported_build_file",
    "Jenkinsfile": "unsupported_ci_file",
    "Procfile": "unsupported_procfile",
}

UNSUPPORTED_EXT_RULES: dict[str, str] = {
    ".sh": "unsupported_shell",
    ".bash": "unsupported_shell",
    ".zsh": "unsupported_shell",
    ".ps1": "unsupported_shell",
    ".bat": "unsupported_shell",
    ".cmd": "unsupported_shell",
    ".go": "unsupported_language",
    ".java": "unsupported_language",
    ".kt": "unsupported_language",
    ".rb": "unsupported_language",
    ".php": "unsupported_language",
    ".cs": "unsupported_language",
    ".tf": "unsupported_iac",
    ".hcl": "unsupported_iac",
    ".yml": "unsupported_yaml",
    ".yaml": "unsupported_yaml",
}

_ZHIYIENV_KEYS: frozenset[str] = frozenset({
    "exclude_dirs",
    "max_file_bytes",
    "mode",
})
_ENV_VAR_KEYS: frozenset[str] = _ZHIYIENV_KEYS | frozenset({
    "wrapper_calls",
    "spawn_boundaries",
    "strict_test_env",
    "strict_third_party_env",
})
_TOP_KEYS: frozenset[str] = _ENV_VAR_KEYS | frozenset({"zhiyienv", "contracts"})
_CONTRACTS_KEYS: frozenset[str] = frozenset({"env_var"})


def _is_supported_path(norm_path: str, name: str, ext: str) -> bool:
    lower_name = name.lower()
    is_docker = any((
        lower_name == "dockerfile",
        lower_name.startswith("dockerfile."),
        lower_name.endswith(".dockerfile"),
    ))
    is_env = name == ".env" or name.startswith(".env.")
    is_ci = norm_path.startswith(".github/workflows/") and ext in {".yml", ".yaml"}
    return any((
        ext in SUPPORTED_CODE_EXTS,
        name in COMPOSE_FILENAMES,
        is_env,
        is_docker,
        is_ci,
    ))


def _validate_unknown_keys(
    section: dict,
    allowed: frozenset[str],
    scope: str,
) -> None:
    unknown = sorted(set(section) - allowed)
    if unknown:
        raise ValueError(f"Unknown config key(s) in {scope}: {', '.join(unknown)}")


def _extract_section(parent: dict, key: str) -> dict:
    val = parent.get(key)
    if val is None:
        return {}
    if not isinstance(val, dict):
        raise ValueError(f"Config section '{key}' must be a dict")
    return val


def _extract_merged_raw(raw_config: dict) -> dict:
    _validate_unknown_keys(raw_config, _TOP_KEYS, "top-level")
    zhiyienv_sec = _extract_section(raw_config, "zhiyienv")
    _validate_unknown_keys(zhiyienv_sec, _ZHIYIENV_KEYS, "zhiyienv")
    contracts_sec = _extract_section(raw_config, "contracts")
    _validate_unknown_keys(contracts_sec, _CONTRACTS_KEYS, "contracts")
    env_var_sec = _extract_section(contracts_sec, "env_var")
    _validate_unknown_keys(env_var_sec, _ENV_VAR_KEYS, "contracts.env_var")
    top_sec = {k: raw_config[k] for k in _ENV_VAR_KEYS & raw_config.keys()}
    merged: dict = {}
    for src in (env_var_sec, zhiyienv_sec, top_sec):
        merged.update(src)
    return merged


def _validate_str_list(val: object, key: str) -> list[str]:
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise ValueError(f"Config '{key}' must be a list of strings")
    return list(val)


def _validate_str_dict(val: object, key: str) -> dict[str, str]:
    if not isinstance(val, dict):
        raise ValueError(f"Config '{key}' must be a dict")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in val.items()):
        raise ValueError(f"Config '{key}' must map strings to strings")
    return dict(val)


def _validate_pos_int(val: object, key: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise ValueError(f"Config '{key}' must be a positive integer")
    return val


def _validate_bool(val: object, key: str) -> bool:
    if not isinstance(val, bool):
        raise ValueError(f"Config '{key}' must be a boolean")
    return val


def _validate_mode(val: object) -> str | None:
    if val is None:
        return None
    if not isinstance(val, str) or val not in ALLOWED_MODES:
        raise ValueError(f"Config 'mode' must be one of {sorted(ALLOWED_MODES)}")
    return val


def is_excluded_dir(name: str, extra_excludes: list[str] | tuple[str, ...] = ()) -> bool:
    return name in DEFAULT_EXCLUDE_DIRS or name in extra_excludes


def classify_unsupported_path(rel_path: str) -> str | None:
    norm = rel_path.replace("\\", "/").lstrip("/")
    if norm.startswith("./"):
        norm = norm[2:]
    name = norm.rsplit("/", 1)[-1]
    ext = f".{name.rsplit('.', 1)[-1].lower()}" if "." in name else ""
    if _is_supported_path(norm, name, ext):
        return None
    if name in UNSUPPORTED_FILENAMES:
        return UNSUPPORTED_FILENAMES[name]
    return UNSUPPORTED_EXT_RULES.get(ext)


def detect_legacy_root_files(root_entries: list[str]) -> list[str]:
    return sorted(entry for entry in root_entries if entry in LEGACY_ROOT_FILES)


def is_os_builtin_key(key: str) -> bool:
    return key in OS_BUILTIN_EXACT_KEYS or key.startswith(OS_BUILTIN_PREFIXES)


def is_frontend_build_key(key: str) -> bool:
    return key.startswith(FRONTEND_BUILD_PREFIXES)


def is_known_infra_image(image: str) -> bool:
    base = image.split("@", 1)[0]
    segment = base.rsplit("/", 1)[-1]
    name = segment.split(":", 1)[0].lower()
    return name in KNOWN_INFRA_IMAGES


def validate_config(raw_config: dict) -> dict:
    if not isinstance(raw_config, dict):
        raise ValueError("Config must be a dict")
    merged = _extract_merged_raw(raw_config)
    return {
        "exclude_dirs": _validate_str_list(merged.get("exclude_dirs", []), "exclude_dirs"),
        "max_file_bytes": _validate_pos_int(
            merged.get("max_file_bytes", MAX_FILE_BYTES),
            "max_file_bytes",
        ),
        "mode": _validate_mode(merged.get("mode", None)),
        "wrapper_calls": _validate_str_list(merged.get("wrapper_calls", []), "wrapper_calls"),
        "spawn_boundaries": _validate_str_dict(
            merged.get("spawn_boundaries", {}),
            "spawn_boundaries",
        ),
        "strict_test_env": _validate_bool(merged.get("strict_test_env", False), "strict_test_env"),
        "strict_third_party_env": _validate_bool(
            merged.get("strict_third_party_env", False),
            "strict_third_party_env",
        ),
    }
