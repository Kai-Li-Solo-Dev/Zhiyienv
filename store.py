import json
import os
import tomllib

try:
    from model import (
        is_nonempty_str,
        is_str_map,
        make_decision,
        normalize_str_list,
    )
    from rules_default import (
        _validate_extra_external,
        _validate_service_owners,
        classify_unsupported_file,
    )
except ModuleNotFoundError:
    import hashlib
    import re

    ROLES = frozenset({"read", "write", "declare", "declare_commented"})
    VERDICTS = frozenset({
        "aligned",
        "missing_declaration",
        "unused_declaration",
        "default_conflict",
        "boundary_mismatch",
        "undecided",
    })
    DECISION_STATUSES = frozenset({
        "accepted",
        "external",
        "ignored_optional",
        "assigned_boundary",
    })

    ENV_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    NAME_PREFIX_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    FINGERPRINT_RE = re.compile(r"[0-9a-f]{12}")


    def require(cond, message):
        if not cond:
            raise ValueError(message)
        return None


    def is_nonempty_str(value):
        return isinstance(value, str) and value.strip() != ""


    def is_line_number(value):
        return isinstance(value, int) and not isinstance(value, bool) and value >= 1


    def is_optional_bool(value):
        return value is None or isinstance(value, bool)


    def is_optional_str(value):
        return value is None or isinstance(value, str)


    def is_optional_nonempty_str(value):
        return value is None or is_nonempty_str(value)


    def is_dict_list(value):
        return isinstance(value, list) and all(isinstance(item, dict) for item in value)


    def is_str_map(value):
        return isinstance(value, dict) and all(is_nonempty_str(k) and is_nonempty_str(v) for k, v in value.items())


    def normalize_str_list(values, field):
        require(isinstance(values, list) and all(is_nonempty_str(v) for v in values), f"invalid {field}")
        return sorted(set(values))


    def check_records(records, keys, field):
        require(isinstance(records, list), f"invalid {field}")
        for record in records:
            require(
                isinstance(record, dict) and all(is_nonempty_str(record.get(k)) for k in keys),
                f"invalid {field}",
            )
        return list(records)


    def is_valid_env_name(name):
        return isinstance(name, str) and ENV_NAME_RE.fullmatch(name) is not None


    def is_valid_fingerprint(value):
        return isinstance(value, str) and FINGERPRINT_RE.fullmatch(value) is not None


    def norm_fingerprint(text):
        require(isinstance(text, str), "text must be str")
        collapsed = " ".join(text.split())
        return hashlib.sha256(collapsed.encode("utf-8")).hexdigest()[:12]


    def count_preceding_backslashes(text, idx):
        n = 0
        j = idx - 1
        while j >= 0 and text[j] == "\\":
            n += 1
            j -= 1
        return n


    def find_closing_quote(value, quote, start):
        for j in range(start, len(value)):
            if value[j] == quote and count_preceding_backslashes(value, j) % 2 == 0:
                return j
        return -1


    def comment_scan_start(value):
        open_idx = len(value) - len(value.lstrip())
        if open_idx < len(value) and value[open_idx] in "'\"":
            close = find_closing_quote(value, value[open_idx], open_idx + 1)
            if close == -1:
                return -1
            return close + 1
        return 0


    def split_inline_comment(value):
        require(isinstance(value, str), "value must be str")
        start = comment_scan_start(value)
        if start == -1:
            return (value, None)
        for idx in range(max(start, 1), len(value)):
            if value[idx] == "#" and value[idx - 1].isspace() and count_preceding_backslashes(value, idx) % 2 == 0:
                return (value[:idx].rstrip(), value[idx:])
        return (value, None)


    def find_matching_brace(text, open_idx):
        depth = 0
        for j in range(open_idx, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    return j
        return -1


    def read_substitution_at(text, i):
        if text[i + 1:i + 2] == "{":
            if find_matching_brace(text, i + 1) == -1:
                return ("", i + 2)
            m = NAME_PREFIX_RE.match(text, i + 2)
            name = m.group(0) if m else ""
            return (name, i + 2 + len(name))
        m = NAME_PREFIX_RE.match(text, i + 1)
        name = m.group(0) if m else ""
        return (name, i + 1 + len(name))


    def collect_vars(text):
        names = []
        i = 0
        while i < len(text):
            if text[i] != "$" or count_preceding_backslashes(text, i) % 2 == 1:
                i += 1
                continue
            name, i = read_substitution_at(text, i)
            if name:
                names.append(name)
        return names


    def extract_substitution_vars(value):
        require(isinstance(value, str), "value must be str")
        s = value.strip()
        if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
            return []
        names = collect_vars(s)
        return list(dict.fromkeys(n for n in names if is_valid_env_name(n)))


    def validate_fact_fields(var, boundary, role, file, line, snippet, required, default, service, is_override, source_rule):
        require(is_valid_env_name(var), "invalid var")
        require(is_nonempty_str(boundary), "invalid boundary")
        require(isinstance(role, str) and role in ROLES, "invalid role")
        require(is_nonempty_str(file), "invalid file")
        require(is_line_number(line), "invalid line")
        require(isinstance(snippet, str), "invalid snippet")
        require(isinstance(source_rule, str), "invalid source_rule")
        require(is_optional_bool(required), "invalid required")
        require(is_optional_str(default), "invalid default")
        require(is_optional_nonempty_str(service), "invalid service")
        require(isinstance(is_override, bool), "invalid is_override")
        require(not (role == "write" and required is not None), "write fact cannot set required")
        return None


    def make_fact(var, boundary, role, file, line, snippet, required=None, default=None, service=None, is_override=False, source_rule=""):
        validate_fact_fields(var, boundary, role, file, line, snippet, required, default, service, is_override, source_rule)
        return {
            "var": var,
            "boundary": boundary.strip(),
            "role": role,
            "file": file.strip(),
            "line": line,
            "snippet": snippet,
            "fingerprint": norm_fingerprint(snippet),
            "required": required,
            "default": default,
            "service": service,
            "is_override": is_override,
            "source_rule": source_rule,
        }


    def make_undecided(kind, boundary, file, line, snippet, reason=""):
        require(is_nonempty_str(kind), "invalid kind")
        require(is_nonempty_str(boundary), "invalid boundary")
        require(is_nonempty_str(file), "invalid file")
        require(is_line_number(line), "invalid line")
        require(isinstance(snippet, str), "invalid snippet")
        require(isinstance(reason, str), "invalid reason")
        return {
            "kind": kind.strip(),
            "boundary": boundary.strip(),
            "file": file.strip(),
            "line": line,
            "snippet": snippet,
            "fingerprint": norm_fingerprint(snippet),
            "reason": reason,
        }


    def validate_verdict_fields(var, boundary, verdict, evidence, rule_id, detail, required, decision):
        require(is_valid_env_name(var), "invalid var")
        require(is_nonempty_str(boundary), "invalid boundary")
        require(is_nonempty_str(rule_id), "invalid rule_id")
        require(isinstance(verdict, str) and verdict in VERDICTS, "invalid verdict")
        require(isinstance(detail, str), "invalid detail")
        require(is_optional_bool(required), "invalid required")
        require(is_dict_list(evidence), "invalid evidence")
        require(decision is None or isinstance(decision, dict), "invalid decision")
        require(verdict == "aligned" or len(evidence) > 0, "non-aligned verdict needs evidence")
        return None


    def make_verdict(var, boundary, verdict, evidence, rule_id, detail="", required=None, decision=None):
        validate_verdict_fields(var, boundary, verdict, evidence, rule_id, detail, required, decision)
        b = boundary.strip()
        return {
            "finding_id": f"{b}::{var}",
            "var": var,
            "boundary": b,
            "verdict": verdict,
            "evidence": list(evidence),
            "rule_id": rule_id.strip(),
            "detail": detail,
            "required": required,
            "decision": decision,
        }


    def make_decision(finding_id, fingerprint, status, reason, target_boundary=None):
        require(is_nonempty_str(finding_id), "invalid finding_id")
        require(is_nonempty_str(reason), "invalid reason")
        require(is_valid_fingerprint(fingerprint), "invalid fingerprint")
        require(isinstance(status, str) and status in DECISION_STATUSES, "invalid status")
        if status == "assigned_boundary":
            require(is_nonempty_str(target_boundary), "assigned_boundary needs target_boundary")
            tb = target_boundary.strip()
        else:
            require(target_boundary is None, "target_boundary must be None")
            tb = None
        return {
            "finding_id": finding_id.strip(),
            "fingerprint": fingerprint,
            "status": status,
            "reason": reason.strip(),
            "target_boundary": tb,
        }


    def make_coverage(scanned, excluded, unsupported, partial_parse, unreadable, undecided_count=0):
        s = normalize_str_list(scanned, "scanned")
        ex = check_records(excluded, ("path", "rule"), "excluded")
        un = check_records(unsupported, ("path", "rule"), "unsupported")
        pp = check_records(partial_parse, ("path", "reason"), "partial_parse")
        ur = check_records(unreadable, ("path", "error"), "unreadable")
        require(isinstance(undecided_count, int) and not isinstance(undecided_count, bool) and undecided_count >= 0, "invalid undecided_count")
        return {
            "scanned_count": len(s),
            "excluded_count": len(ex),
            "unsupported_count": len(un),
            "partial_parse_count": len(pp),
            "unreadable_count": len(ur),
            "undecided_count": undecided_count,
            "scanned": s,
            "excluded": ex,
            "unsupported": un,
            "partial_parse": pp,
            "unreadable": ur,
        }


    def make_provenance(tool_version, rule_sets, readers):
        require(is_nonempty_str(tool_version), "invalid tool_version")
        require(is_str_map(rule_sets), "invalid rule_sets")
        r = normalize_str_list(readers, "readers")
        return {
            "tool_version": tool_version.strip(),
            "rule_sets": dict(sorted(rule_sets.items())),
            "readers": r,
        }

    import re

    try:
        from model import is_nonempty_str
    except ModuleNotFoundError:
        def is_nonempty_str(value):
            return isinstance(value, str) and bool(value.strip())

    RULE_SET_NAME = "default"
    RULE_SET_VERSION = "default-v1"

    DEFAULT_BOUNDARIES = (
        "app_runtime",
        "frontend_build",
        "container_build",
        "third_party_service",
        "ci",
        "test",
        "os_builtin",
    )

    FRONTEND_PREFIXES = ("VITE_", "NEXT_PUBLIC_", "REACT_APP_", "PUBLIC_")

    BUILTIN_PREFIXES = (
        "GITHUB_",
        "ACTIONS_",
        "RUNNER_",
        "NPM_",
        "NPM_CONFIG_",
        "CARGO_",
        "PYTEST_",
        "NEXT_RUNTIME",
        "UV_",
        "PIP_",
        "POETRY_",
        "PNPM_",
        "YARN_",
    )

    BUILTIN_EXACT = frozenset({
        "PATH", "HOME", "USER", "USERNAME", "LOGNAME", "SHELL", "PWD", "OLDPWD",
        "TERM", "COLORTERM", "NO_COLOR", "FORCE_COLOR", "CLICOLOR", "CLICOLOR_FORCE",
        "TZ", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP", "CI",
        "NODE_ENV", "NODE_OPTIONS", "PYTHONPATH", "PYTHONUNBUFFERED",
        "PYTHONDONTWRITEBYTECODE", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
        "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy",
        "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
        "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
        "EDITOR", "VISUAL", "PAGER", "HOSTNAME", "PORT", "HOST", "USERPROFILE",
        "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "COMSPEC", "OUT_DIR", "RUST_LOG",
        "RUST_BACKTRACE", "NETRC", "DEBUG", "NEXT_TELEMETRY_DISABLED", "VERCEL",
        "VERCEL_ENV", "VERCEL_URL", "WSL_DISTRO_NAME", "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_SYSTEM", "CUDA_VISIBLE_DEVICES",
    })

    KNOWN_INFRA_IMAGES = frozenset({
        "postgres", "postgresql", "postgis", "mysql", "mariadb", "redis", "valkey",
        "clickhouse", "clickhouse-server", "mongo", "mongodb", "nginx", "caddy",
        "traefik", "haproxy", "adminer", "pgadmin", "pgadmin4", "mailcatcher",
        "mailpit", "mailhog", "minio", "rabbitmq", "kafka", "zookeeper",
        "elasticsearch", "opensearch", "grafana", "prometheus", "memcached",
        "nats", "localstack", "alpine", "busybox", "ubuntu", "debian",
    })

    TEST_SERVICE_TOKENS = ("test", "playwright", "e2e", "cypress")
    TEST_SERVICE_PATTERN = re.compile("|".join(TEST_SERVICE_TOKENS))

    SECRET_SUBSTRINGS = ("SECRET", "PASSWORD", "PRIVATE_KEY", "API_KEY", "TOKEN", "PASSWD")

    TEST_DIR_SEGMENTS = frozenset({"tests", "test", "__tests__", "spec", "specs", "fixtures", "e2e"})
    TEST_BASENAME_SUFFIXES = ("_test.py", ".test.ts", ".test.js", ".spec.ts", ".spec.js")
    OVERRIDE_SUFFIXES = (".override.yml", ".override.yaml", ".dev.yml", ".dev.yaml")
    SHELL_SUFFIXES = (".sh", ".bash", ".zsh")
    TERRAFORM_SUFFIXES = (".tf", ".tfvars")
    YAML_SUFFIXES = (".yml", ".yaml")
    K8S_DIR_SEGMENTS = frozenset({"k8s", "kubernetes", "helm", "charts"})


    def _validate_extra_external(extra_external):
        if extra_external is None:
            return None
        if not isinstance(extra_external, list):
            raise ValueError("extra_external must be None or list[str]")
        for x in extra_external:
            if not isinstance(x, str):
                raise ValueError("extra_external must be None or list[str]")
        return None


    def is_builtin_var(name, extra_external=None):
        if not isinstance(name, str):
            raise ValueError("name must be a str")
        _validate_extra_external(extra_external)
        if name in BUILTIN_EXACT:
            return True
        if name.startswith(BUILTIN_PREFIXES):
            return True
        return extra_external is not None and name in extra_external


    def is_frontend_var(name):
        if not isinstance(name, str):
            raise ValueError("name must be a str")
        return name.startswith(FRONTEND_PREFIXES)


    def is_test_path(rel_path):
        if not isinstance(rel_path, str):
            raise ValueError("rel_path must be a str")
        parts = rel_path.replace("\\", "/").split("/")
        base = parts[-1].lower()
        return any((
            bool(TEST_DIR_SEGMENTS.intersection(parts[:-1])),
            base.startswith(("test_", "test-")),
            base.endswith(TEST_BASENAME_SUFFIXES),
            "playwright" in base,
            ".test." in base,
        ))


    def is_override_config_path(rel_path):
        if not isinstance(rel_path, str):
            raise ValueError("rel_path must be a str")
        base = rel_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base == ".env.local":
            return True
        if base.endswith(OVERRIDE_SUFFIXES):
            return True
        return base.startswith(".env.") and base.endswith(".local")


    def classify_unsupported_file(rel_path):
        if not isinstance(rel_path, str):
            raise ValueError("rel_path must be a str")
        parts = rel_path.replace("\\", "/").lower().split("/")
        base = parts[-1]
        k8s_hit = base.endswith(YAML_SUFFIXES) and bool(K8S_DIR_SEGMENTS.intersection(parts[:-1]))
        rules = (
            (base.endswith(SHELL_SUFFIXES), "unsupported_shell"),
            (base.endswith(".go"), "unsupported_go"),
            (base.endswith(TERRAFORM_SUFFIXES), "unsupported_terraform"),
            (k8s_hit, "unsupported_k8s_helm"),
        )
        for hit, kind in rules:
            if hit:
                return kind
        return None


    def _validate_compose_scalars(service_name, has_build, image, repo_name):
        checks = (
            (not is_nonempty_str(service_name), "service_name must be a non-empty str"),
            (not is_nonempty_str(repo_name), "repo_name must be a non-empty str"),
            (not isinstance(has_build, bool), "has_build must be a bool"),
            (not isinstance(image, (str, type(None))), "image must be None or str"),
        )
        for bad, msg in checks:
            if bad:
                raise ValueError(msg)
        return None


    def _validate_service_owners(service_owners):
        if service_owners is None:
            return None
        if not isinstance(service_owners, dict):
            raise ValueError("service_owners must be None or dict[str, str]")
        for k, v in service_owners.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError("service_owners must be None or dict[str, str]")
        return None


    def _image_parts(image):
        s = image.strip().strip('"').strip("'")
        s = s.split("@", 1)[0]
        segments = s.split("/")
        last = segments[-1].split(":", 1)[0]
        img = "/".join(segments[:-1] + [last]).lower()
        return (img, last.lower())


    def _is_known_infra(img, last_seg):
        if last_seg in KNOWN_INFRA_IMAGES:
            return True
        return any(seg in KNOWN_INFRA_IMAGES for seg in img.split("/"))


    def _classify_compose_image(image, repo_name):
        img, last_seg = _image_parts(image)
        if _is_known_infra(img, last_seg):
            return {"boundary": "third_party_service", "rule_id": "default.known_infra_image", "undecided": False}
        if "${" in image:
            return {"boundary": "app_runtime", "rule_id": "default.compose_image_template", "undecided": False}
        rn = repo_name.strip().lower().replace("_", "-")
        if rn in img or last_seg == rn:
            return {"boundary": "app_runtime", "rule_id": "default.compose_self_image", "undecided": False}
        return {"boundary": None, "rule_id": "default.unknown_service_owner", "undecided": True}


    def classify_compose_service(service_name, has_build, image, repo_name, service_owners=None):
        _validate_compose_scalars(service_name, has_build, image, repo_name)
        _validate_service_owners(service_owners)
        owners = service_owners or {}
        if service_name in owners:
            return {"boundary": owners[service_name], "rule_id": "config.service_owner_override", "undecided": False}
        if TEST_SERVICE_PATTERN.search(service_name.lower()):
            return {"boundary": "test", "rule_id": "default.test_service", "undecided": False}
        if has_build:
            return {"boundary": "app_runtime", "rule_id": "default.compose_build", "undecided": False}
        if image:
            return _classify_compose_image(image, repo_name)
        return {"boundary": "app_runtime", "rule_id": "default.compose_default_app", "undecided": False}


    def default_mismatch_rules():
        return {
            "build_boundaries": ["container_build"],
            "runtime_boundaries": ["app_runtime"],
            "public_boundaries": ["frontend_build"],
            "secret_substrings": list(SECRET_SUBSTRINGS),
        }


def _require_nonempty_path(repo_path):
    if not is_nonempty_str(repo_path):
        raise ValueError("repo_path must be a non-empty string")
    return repo_path


def _walk_files(repo_path):
    out = []
    for root, dirs, files in os.walk(repo_path):
        dirs.sort()
        rel_root = os.path.relpath(root, repo_path)
        prefix = "" if rel_root == "." else rel_root.replace(os.sep, "/") + "/"
        for name in sorted(files):
            out.append(prefix + name)
    return sorted(out)


def _dir_exclusion_rule(rel_path, exclude_dirs):
    parts = rel_path.split("/")[:-1]
    for part in parts:
        if part in exclude_dirs:
            return "excluded_dir"
    return None


def _special_name_kind(name):
    if name == ".env" or name.startswith(".env."):
        return "env_file"
    if name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile"):
        return "dockerfile"
    return None


def _file_kind(rel_path):
    name = rel_path.rsplit("/", 1)[-1].lower()
    kinds = {
        ".py": "python",
        ".js": "js_ts",
        ".ts": "js_ts",
        ".jsx": "js_ts",
        ".tsx": "js_ts",
        ".mjs": "js_ts",
        ".cjs": "js_ts",
        ".rs": "rust",
    }
    found = kinds.get(os.path.splitext(name)[1]) or _special_name_kind(name)
    if found is not None:
        return found
    if not name.endswith((".yml", ".yaml")):
        return None
    if "compose" in name:
        return "compose"
    if rel_path.startswith(".github/workflows/"):
        return "ci"
    return None


def _classify(rel_path):
    kind = _file_kind(rel_path)
    if kind is not None:
        return (kind, None)
    rule = classify_unsupported_file(rel_path)
    if rule is None:
        return ("skip", None)
    return ("unsupported", {"path": rel_path, "rule": rule})


def _safe_size(full_path):
    try:
        return (os.path.getsize(full_path), "")
    except OSError as exc:
        return (-1, str(exc))


def _read_text(full_path):
    try:
        with open(full_path, "r", encoding="utf-8") as fh:
            return (fh.read(), "")
    except (OSError, UnicodeError) as exc:
        return (None, str(exc))


def _file_record(repo_path, rel, exclude_files, max_file_bytes):
    name = rel.rsplit("/", 1)[-1]
    if name in exclude_files:
        return {"key": "excluded", "item": {"path": rel, "rule": "excluded_file"}}
    full = os.path.join(repo_path, *rel.split("/"))
    size, err = _safe_size(full)
    if size < 0:
        return {"key": "unreadable", "item": {"path": rel, "error": err}}
    if size > max_file_bytes:
        return {"key": "excluded", "item": {"path": rel, "rule": "max_file_bytes"}}
    kind, extra = _classify(rel)
    if kind in ("skip", "unsupported"):
        return {"key": kind, "item": extra}
    text, rerr = _read_text(full)
    if text is None:
        return {"key": "unreadable", "item": {"path": rel, "error": rerr}}
    return {"key": "files", "item": {"path": rel, "kind": kind, "text": text}}


def _walk_collect(repo_path, exclude_dirs, exclude_files, max_file_bytes):
    result = {"files": [], "scanned": [], "excluded": [], "unsupported": [], "unreadable": []}
    for rel in _walk_files(repo_path):
        rule = _dir_exclusion_rule(rel, exclude_dirs)
        if rule is not None:
            result["excluded"].append({"path": rel, "rule": rule})
            continue
        rec = _file_record(repo_path, rel, exclude_files, max_file_bytes)
        if rec["key"] == "skip":
            continue
        result[rec["key"]].append(rec["item"])
        if rec["key"] == "files":
            result["scanned"].append(rec["item"]["path"])
    return result


def walk_repo(repo_path, exclude_dirs=None, exclude_files=None, max_file_bytes=512000):
    base = _require_nonempty_path(repo_path)
    if not os.path.isdir(base):
        raise ValueError("repo_path is not an existing directory: " + base)
    if type(max_file_bytes) is not int or max_file_bytes <= 0:
        raise ValueError("max_file_bytes must be a positive int")
    dirs = {".git", "node_modules", ".venv", "venv", "target", "dist", "build", "__pycache__", ".next", ".mypy_cache", ".pytest_cache", ".ruff_cache", "vendor", "coverage", ".tox"} | set(exclude_dirs or [])
    files = {".zhiyienv.json", "zhiyienv.decisions.json", "zhiyienv.toml"} | set(exclude_files or [])
    return _walk_collect(base, dirs, files, max_file_bytes)


def _default_config():
    return {
        "exclude_dirs": [],
        "exclude_files": [],
        "extra_external": [],
        "service_owners": {},
        "reconcile_boundaries": None,
        "mode": "service",
    }


def _normalize_config(table):
    if not isinstance(table, dict):
        raise ValueError("zhiyienv table must be a table")
    out = _default_config()
    out["exclude_dirs"] = normalize_str_list(table.get("exclude_dirs", []), "exclude_dirs")
    out["exclude_files"] = normalize_str_list(table.get("exclude_files", []), "exclude_files")
    extra = normalize_str_list(table.get("extra_external", []), "extra_external")
    _validate_extra_external(extra)
    out["extra_external"] = extra
    owners = table.get("service_owners")
    if owners is None:
        owners = {}
    if not is_str_map(owners):
        raise ValueError("service_owners must be a map of strings to strings")
    _validate_service_owners(owners)
    out["service_owners"] = dict(owners)
    rb = table.get("reconcile_boundaries")
    out["reconcile_boundaries"] = None if rb is None else normalize_str_list(rb, "reconcile_boundaries")
    mode = table.get("mode", "service")
    if mode not in ("service", "cli", "library"):
        raise ValueError("mode must be 'service', 'cli', or 'library'")
    out["mode"] = mode
    return out


def load_config(repo_path):
    base = _require_nonempty_path(repo_path)
    path = os.path.join(base, "zhiyienv.toml")
    if not os.path.isfile(path):
        return _default_config()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeError) as exc:
        raise ValueError("cannot read zhiyienv.toml: " + str(exc))
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError("invalid zhiyienv.toml: " + str(exc))
    return _normalize_config(data.get("zhiyienv", {}))


def _read_json(path, label):
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeError) as exc:
        raise ValueError("cannot read " + label + ": " + str(exc))
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON in " + label + ": " + str(exc))


def _write_json(path, data, label):
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as exc:
        raise ValueError("cannot write " + label + ": " + str(exc))


def _validate_decision(item):
    if not isinstance(item, dict):
        raise ValueError("decision must be an object")
    return make_decision(
        item.get("finding_id"),
        item.get("fingerprint"),
        item.get("status"),
        item.get("reason"),
        item.get("target_boundary"),
    )


def load_decisions(repo_path):
    base = _require_nonempty_path(repo_path)
    path = os.path.join(base, "zhiyienv.decisions.json")
    if not os.path.isfile(path):
        return []
    data = _read_json(path, "zhiyienv.decisions.json")
    if not isinstance(data, list):
        raise ValueError("zhiyienv.decisions.json must contain a list")
    return [_validate_decision(item) for item in data]


def save_decisions(repo_path, decisions):
    base = _require_nonempty_path(repo_path)
    if not isinstance(decisions, list):
        raise ValueError("decisions must be a list")
    cleaned = [_validate_decision(d) for d in decisions]
    path = os.path.join(base, "zhiyienv.decisions.json")
    _write_json(path, cleaned, "zhiyienv.decisions.json")
    return path


def load_baseline(repo_path):
    base = _require_nonempty_path(repo_path)
    path = os.path.join(base, ".zhiyienv.json")
    if not os.path.isfile(path):
        return None
    data = _read_json(path, ".zhiyienv.json")
    if not isinstance(data, dict):
        raise ValueError(".zhiyienv.json must contain an object")
    return data


def save_baseline(repo_path, baseline):
    base = _require_nonempty_path(repo_path)
    if not isinstance(baseline, dict):
        raise ValueError("baseline must be a dict")
    path = os.path.join(base, ".zhiyienv.json")
    _write_json(path, baseline, ".zhiyienv.json")
    return path
