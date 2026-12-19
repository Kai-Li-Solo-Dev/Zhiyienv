from __future__ import annotations

from zhiyienv.core import schema_core

ENV_VAR_CONTRACT_KIND: str = "env_var"

ALLOWED_DECISION_STATUSES: frozenset[str] = frozenset({
    "accepted",
    "external",
    "ignored_optional",
    "assigned_boundary",
})

EXEMPT_BOUNDARIES: frozenset[str] = frozenset({
    "os_builtin",
    "external_process",
    "third_party_service",
})

OS_BUILTIN_EXACT: frozenset[str] = frozenset({
    "PATH", "HOME", "USER", "SHELL", "TERM", "TZ", "PWD",
    "TMPDIR", "TEMP", "TMP", "LANG", "VIRTUAL_ENV", "NO_COLOR", "CI",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "no_proxy",
    "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED",
})

OS_BUILTIN_PREFIXES: tuple[str, ...] = (
    "LC_", "XDG_", "UV_", "PIP_", "CARGO_", "RUSTUP_", "NPM_", "NODE_",
)

FRONTEND_PREFIXES: tuple[str, ...] = (
    "VITE_", "NEXT_PUBLIC_", "REACT_APP_", "NUXT_PUBLIC_", "PUBLIC_",
)

KNOWN_INFRA_IMAGES: frozenset[str] = frozenset({
    "postgres", "mysql", "mariadb", "redis", "mongo", "mongodb",
    "rabbitmq", "kafka", "minio", "elasticsearch",
    "nginx", "traefik", "caddy", "mailhog", "mailpit", "localstack",
})

_ALLOWED_CONFIG_KEYS: frozenset[str] = frozenset({
    "wrapper_calls",
    "spawn_boundaries",
    "strict_test_env",
    "strict_third_party_env",
})


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty str")
    return value


def _require_bool(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool")
    return value


def _validate_non_empty_str_list(value: object, name: str, allow_empty: bool) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    if not allow_empty and not value:
        raise ValueError(f"{name} must be a non-empty list")
    for idx, item in enumerate(value):
        _require_non_empty_str(item, f"{name}[{idx}]")
    return list(value)


def _validate_spawn_boundary_value(value: object, key: str) -> str | list[str] | dict[str, bool]:
    if isinstance(value, str):
        return _require_non_empty_str(value, f"spawn_boundaries[{key!r}]")
    if isinstance(value, list):
        return _validate_non_empty_str_list(value, f"spawn_boundaries[{key!r}]", allow_empty=False)
    if isinstance(value, dict) and set(value.keys()) == {"external"} and isinstance(value["external"], bool):
        return {"external": value["external"]}
    raise ValueError(f"spawn_boundaries[{key!r}] has invalid boundary value")


def _validate_spawn_boundaries(raw_boundaries: object) -> dict[str, str | list[str] | dict[str, bool]]:
    if not isinstance(raw_boundaries, dict):
        raise ValueError("spawn_boundaries must be a dict")
    return {
        _require_non_empty_str(k, "spawn_boundaries key"): _validate_spawn_boundary_value(v, k)
        for k, v in raw_boundaries.items()
    }


def is_os_builtin_key(key: str) -> bool:
    _require_non_empty_str(key, "key")
    return key in OS_BUILTIN_EXACT or key.startswith(OS_BUILTIN_PREFIXES)


def classify_key_boundary(key: str, default_boundary: str = "app_runtime") -> str:
    _require_non_empty_str(key, "key")
    _require_non_empty_str(default_boundary, "default_boundary")
    if is_os_builtin_key(key):
        return "os_builtin"
    if key.startswith(FRONTEND_PREFIXES):
        return "frontend_build"
    return default_boundary


def is_known_infra_image(image: str) -> bool:
    name = _require_non_empty_str(image, "image").rsplit("/", 1)[-1]
    name = name.split("@", 1)[0].split(":", 1)[0].lower()
    return name in KNOWN_INFRA_IMAGES


def is_dev_override_filename(filename: str) -> bool:
    base = _require_non_empty_str(filename, "filename").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return (
        "override" in base
        or ".dev." in base
        or ".local." in base
        or base.endswith((".dev.yml", ".dev.yaml"))
    )


def validate_env_var_config(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("env_var config must be a dict")
    unknown = set(raw.keys()) - _ALLOWED_CONFIG_KEYS
    if unknown:
        raise ValueError(f"unknown env_var config keys: {sorted(unknown)}")
    return {
        "wrapper_calls": _validate_non_empty_str_list(raw.get("wrapper_calls", []), "wrapper_calls", allow_empty=True),
        "spawn_boundaries": _validate_spawn_boundaries(raw.get("spawn_boundaries", {})),
        "strict_test_env": _require_bool(raw.get("strict_test_env", False), "strict_test_env"),
        "strict_third_party_env": _require_bool(raw.get("strict_third_party_env", False), "strict_third_party_env"),
    }
