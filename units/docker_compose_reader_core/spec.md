# Unit Spec: `docker_compose_reader_core`

- **Module Path**: `zhiyienv/readers/docker_compose_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`, `yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-DCR-01 (Multi-Stage `Dockerfile*` Extractor)**:
  - `extract_dockerfile(file_path: str, content: str) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Track stages from `FROM <img...> [AS <name>]` -> `enclosing_qualname = f"stage:{name_or_index}"` (default `"stage:0"`).
    - `ARG KEY[=default]` -> `boundary_providers` with `boundary="container_build"`, `kind="dockerfile_arg"`.
    - `ENV KEY=val` or `ENV KEY val` -> `boundary_providers` with `boundary="app_runtime"`, `kind="dockerfile_env"`.
    - Return `{"consumers": [], "providers": providers, "blind_spots": []}`.

- **SPEC-DCR-02 (`compose*.yml` Extractor with `yaml_subset_core`)**:
  - `extract_compose(file_path: str, content: str) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Parse via `yaml_subset_core.parse_yaml_subset(content, file_path, contract_kind="env_var", boundary="app_runtime")` and preserve ALL returned `blind_spots`.
    - For each service under `services:` (`enclosing_qualname = f"services.{svc}"`):
      - Classify service boundary: `"third_party_service"` if `image` matches a known infra image name (`postgres`, `redis`, `mysql`, `mariadb`, `mongo`, `rabbitmq`, `kafka`, `minio`, `nginx`, `mailhog`, `mailpit`, `localstack`, `elasticsearch`, `traefik`, `caddy`), else `"app_runtime"`.
      - Extract `environment:` entries (list `KEY=VAL`/`KEY` or mapping `KEY: VAL`) as `boundary_providers` (and `${VAR:-default}` interpolations as `boundary_consumers` when referencing host `.env`).
    - Return `{"consumers": consumers, "providers": providers, "blind_spots": blind_spots}`.
