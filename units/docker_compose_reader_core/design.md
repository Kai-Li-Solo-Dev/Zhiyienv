# Design: `docker_compose_reader_core`

- **Module**: `zhiyienv/readers/docker_compose_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `zhiyienv.core.schema_core`, `zhiyienv.readers.yaml_subset_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Data Contracts

### 1. `extract_dockerfile(file_path: str, content: str) -> dict` (`SPEC-DCR-01`)
- **Validation**: `file_path` must be non-empty `str`; `content` must be `str` (else `ValueError`).
- **Logical line assembly**:
  - Joins backslash-continued (`\`) lines while recording the starting 1-based line number and skipping blank/comment lines.
- **Stage tracking**:
  - Default `stage = "stage:0"`, `stage_idx = 0`.
  - On `FROM <img...> [AS <name>]` (case-insensitive): if `AS <name>` is present, `stage = f"stage:{name}"`; else `stage = f"stage:{stage_idx}"`. Increments `stage_idx` after each `FROM`.
- **Instruction extraction**:
  - `ARG KEY[=default]` -> `boundary_providers` with `boundary="container_build"`, `kind="dockerfile_arg"`, `enclosing_qualname=stage`, `metadata={"has_default": bool, "default": default_or_none}`.
  - `ENV KEY=val [KEY2=val2 ...]` or `ENV KEY val` -> `boundary_providers` with `boundary="app_runtime"`, `kind="dockerfile_env"`, `enclosing_qualname=stage`, `metadata={"has_default": True, "default": val}`.
- **Return shape**: `{"consumers": [], "providers": providers, "blind_spots": []}`.

### 2. `extract_compose(file_path: str, content: str) -> dict` (`SPEC-DCR-02`)
- **Validation**: `file_path` must be non-empty `str`; `content` must be `str` (else `ValueError`).
- **YAML subset parsing**:
  - Calls `yaml_subset_core.parse_yaml_subset(content, file_path, contract_kind="env_var", boundary="app_runtime")`.
  - Preserves ALL returned `blind_spots` without filtering or clearing.
- **Service extraction**:
  - Iterates `data["services"]` when it is a `dict`.
  - `enclosing_qualname = f"services.{svc_name}"`.
  - Service boundary classification: extracts base image name (stripping registry prefix, `@digest`, `:tag`, lowercased) and checks against known infra images (`postgres`, `redis`, `mysql`, `mariadb`, `mongo`, `mongodb`, `rabbitmq`, `kafka`, `minio`, `nginx`, `mailhog`, `mailpit`, `localstack`, `elasticsearch`, `traefik`, `caddy`). Matches -> `"third_party_service"`, else `"app_runtime"`.
  - `environment:` entries:
    - List form (`KEY=VAL` or `KEY`): emits `boundary_providers` (`kind="compose_environment"`, `boundary=svc_boundary`).
    - Mapping form (`KEY: VAL`): emits `boundary_providers` (`kind="compose_environment"`, `boundary=svc_boundary`).
    - Scans string values for `${VAR}` / `${VAR:-default}` / `${VAR-default}` interpolations and emits `boundary_consumers` (`kind="compose_interpolation"`, `boundary="host_env"`, `metadata={"had_default": bool, "default": default_or_none}`).
- **Return shape**: `{"consumers": consumers, "providers": providers, "blind_spots": blind_spots}`.
