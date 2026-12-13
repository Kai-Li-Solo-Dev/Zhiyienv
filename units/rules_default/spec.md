# rules_default Specification

## Goal
Swappable default-v1 classification rule set for `zhiyienv` (zero I/O, zero LLM, Python stdlib + `model` only). Centralizes all project-level classification taxonomies and heuristics outside the fixed core (`model` and `core_reconcile`): 7 default boundaries, OS/runtime/toolchain built-in variables, frontend build prefixes, known third-party infra Docker images, test path/service detection, dev-override config filenames, and unsupported file-type blind-spot patterns.

## Requirements
1. **Rule-Set Metadata & Taxonomies (`RULE_SET_NAME`, `RULE_SET_VERSION`, `DEFAULT_BOUNDARIES`, `FRONTEND_PREFIXES`, `BUILTIN_PREFIXES`, `BUILTIN_EXACT`, `KNOWN_INFRA_IMAGES`, `TEST_SERVICE_TOKENS`, `SECRET_SUBSTRINGS`)**:
   - Export:
     - `RULE_SET_NAME = "default"`
     - `RULE_SET_VERSION = "default-v1"`
     - `DEFAULT_BOUNDARIES = ("app_runtime", "frontend_build", "container_build", "third_party_service", "ci", "test", "os_builtin")`
     - `FRONTEND_PREFIXES = ("VITE_", "NEXT_PUBLIC_", "REACT_APP_", "PUBLIC_")`
     - `BUILTIN_PREFIXES = ("GITHUB_", "ACTIONS_", "RUNNER_", "NPM_", "NPM_CONFIG_", "CARGO_", "PYTEST_", "NEXT_RUNTIME", "UV_", "PIP_", "POETRY_", "PNPM_", "YARN_")`
     - `BUILTIN_EXACT`: `frozenset` of standard OS/runtime/proxy/TLS/platform vars (`PATH`, `HOME`, `USER`, `USERNAME`, `LOGNAME`, `SHELL`, `PWD`, `OLDPWD`, `TERM`, `COLORTERM`, `NO_COLOR`, `FORCE_COLOR`, `CLICOLOR`, `CLICOLOR_FORCE`, `TZ`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TEMP`, `TMP`, `CI`, `NODE_ENV`, `NODE_OPTIONS`, `PYTHONPATH`, `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE`, `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, `ALL_PROXY`, `http_proxy`, `https_proxy`, `no_proxy`, `all_proxy`, `SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_STATE_HOME`, `EDITOR`, `VISUAL`, `PAGER`, `HOSTNAME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `SYSTEMROOT`, `COMSPEC`, `OUT_DIR`, `RUST_LOG`, `RUST_BACKTRACE`, `NETRC`, `NEXT_TELEMETRY_DISABLED`, `VERCEL`, `VERCEL_ENV`, `VERCEL_URL`, `WSL_DISTRO_NAME`, `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM`, `CUDA_VISIBLE_DEVICES`). App-level config names such as `DEBUG`, `PORT`, and `HOST` are intentionally excluded so they are treated as normal application variables.
     - `KNOWN_INFRA_IMAGES`: `frozenset` of common third-party container image names (`postgres`, `postgresql`, `postgis`, `mysql`, `mariadb`, `redis`, `valkey`, `clickhouse`, `clickhouse-server`, `mongo`, `mongodb`, `nginx`, `caddy`, `traefik`, `haproxy`, `adminer`, `pgadmin`, `pgadmin4`, `mailcatcher`, `mailpit`, `mailhog`, `minio`, `rabbitmq`, `kafka`, `zookeeper`, `elasticsearch`, `opensearch`, `grafana`, `prometheus`, `memcached`, `nats`, `localstack`, `alpine`, `busybox`, `ubuntu`, `debian`).
     - `TEST_SERVICE_TOKENS = ("test", "playwright", "e2e", "cypress")` (and compiled regex `TEST_SERVICE_PATTERN = re.compile("|".join(TEST_SERVICE_TOKENS))`)
     - `SECRET_SUBSTRINGS = ("SECRET", "PASSWORD", "PRIVATE_KEY", "API_KEY", "TOKEN", "PASSWD")`
     - Path/suffix helper constants: `TEST_DIR_SEGMENTS = frozenset({"tests", "test", "__tests__", "spec", "specs", "fixtures", "e2e"})`, `TEST_BASENAME_SUFFIXES = ("_test.py", ".test.ts", ".test.js", ".spec.ts", ".spec.js")`, `OVERRIDE_SUFFIXES = (".override.yml", ".override.yaml", ".dev.yml", ".dev.yaml")`, `SHELL_SUFFIXES = (".sh", ".bash", ".zsh")`, `TERRAFORM_SUFFIXES = (".tf", ".tfvars")`, `YAML_SUFFIXES = (".yml", ".yaml")`, `K8S_DIR_SEGMENTS = frozenset({"k8s", "kubernetes", "helm", "charts"})`.

2. **Variable Classifiers (`is_builtin_var`, `is_frontend_var`)**:
   - `is_builtin_var(name: str, extra_external: list[str] | None = None) -> bool`:
     - Raise `ValueError` if `not isinstance(name, str)`, or if `extra_external` is not `None` and not a `list` of `str`.
     - Return `True` iff `name in BUILTIN_EXACT`, `name.startswith(BUILTIN_PREFIXES)`, or (`extra_external is not None` and `name in extra_external`).
   - `is_frontend_var(name: str) -> bool`:
     - Raise `ValueError` if `not isinstance(name, str)`.
     - Return `True` iff `name.startswith(FRONTEND_PREFIXES)`.

3. **Path Classifiers (`is_test_path`, `is_override_config_path`, `classify_unsupported_file`)**:
   - `is_test_path(rel_path: str) -> bool`:
     - Raise `ValueError` if `not isinstance(rel_path, str)`.
     - Normalize `\\` to `/`. Return `True` iff any directory segment is in `{"tests", "test", "__tests__", "spec", "specs", "fixtures", "e2e"}`, OR basename (lowercased) starts with `"test_"` / `"test-"`, ends with `("_test.py", ".test.ts", ".test.js", ".spec.ts", ".spec.js")`, or contains `"playwright"` or `".test."`.
   - `is_override_config_path(rel_path: str) -> bool`:
     - Raise `ValueError` if `not isinstance(rel_path, str)`.
     - Basename lowercased: return `True` iff it matches `*.override.yml`, `*.override.yaml`, `*.dev.yml`, `*.dev.yaml`, `.env.local`, or ends with `.local` while starting with `.env.`.
   - `classify_unsupported_file(rel_path: str) -> str | None`:
     - Raise `ValueError` if `not isinstance(rel_path, str)`.
     - Normalize `\\` to `/`, lowercase path and basename:
       - Ends with `(".sh", ".bash", ".zsh")` → `"unsupported_shell"`
       - Ends with `".go"` → `"unsupported_go"`
       - Ends with `(".tf", ".tfvars")` → `"unsupported_terraform"`
       - Any directory segment in `{"k8s", "kubernetes", "helm", "charts"}` and ends with `(".yml", ".yaml")` → `"unsupported_k8s_helm"`
       - Otherwise return `None`.

4. **Compose Service Boundary Classifier (`classify_compose_service`)**:
   - Inputs: `service_name: str`, `has_build: bool`, `image: str | None`, `repo_name: str`, `service_owners: dict[str, str] | None = None`.
   - Raise `ValueError` if `service_name` or `repo_name` is not non-empty `str` (after `.strip()`), `not isinstance(has_build, bool)`, `image` is not `None | str`, or `service_owners` is not `None | dict` of `str -> str`.
   - Resolution order (first match wins):
     - (a) `service_owners` contains `service_name` → `{"boundary": service_owners[service_name], "rule_id": "config.service_owner_override", "undecided": False}`.
     - (b) Lowercased `service_name` matches any token in `TEST_SERVICE_TOKENS` (via `TEST_SERVICE_PATTERN.search`) → `{"boundary": "test", "rule_id": "default.test_service", "undecided": False}`.
     - (c) `has_build is True` → `{"boundary": "app_runtime", "rule_id": "default.compose_build", "undecided": False}`.
     - (d) `image` is a non-empty `str`:
        - Strip quotes, digest (`@...`), and tag (`:...`), lowercase to `img`, take last path segment `last_seg`.
        - If `last_seg in KNOWN_INFRA_IMAGES` or any `/` segment is in `KNOWN_INFRA_IMAGES` → `{"boundary": "third_party_service", "rule_id": "default.known_infra_image", "undecided": False}`.
        - If `"${"` in `image` → `{"boundary": "app_runtime", "rule_id": "default.compose_image_template", "undecided": False}`.
        - Normalize `rn = repo_name.strip().lower().replace("_", "-")`; if `rn in img` or `last_seg == rn` → `{"boundary": "app_runtime", "rule_id": "default.compose_self_image", "undecided": False}`.
        - Otherwise → `{"boundary": None, "rule_id": "default.unknown_service_owner", "undecided": True}`.
     - (e) No `build` and no `image` → `{"boundary": "app_runtime", "rule_id": "default.compose_default_app", "undecided": False}`.

5. **Default Mismatch Rules Provider (`default_mismatch_rules`)**:
   - No parameters.
   - Return `{"build_boundaries": ["container_build"], "runtime_boundaries": ["app_runtime"], "public_boundaries": ["frontend_build"], "secret_substrings": list(SECRET_SUBSTRINGS)}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library.
- Designed to be swapped or overridden per project without modifying `model` or `core_reconcile`.
