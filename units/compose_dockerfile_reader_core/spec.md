# Unit Spec: `compose_dockerfile_reader_core`

- **Module Path**: `zhiyienv/readers/compose_dockerfile_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`, `yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-CDR-01 (Dockerfile & Docker Compose Providers + Launch Edges)**:
  - `extract_dockerfile(file_path: str, content: str) -> dict`:
    - `scope_id = f"dockerfile:{file_path}"`.
    - Extracts `ENV` / `ARG` providers; extracts `CMD` / `ENTRYPOINT` into `launch_edges` (`repo_target` for script/module like `["python", "worker.py"]`, `external_binary` otherwise).
    - Returns `{"consumers": [], "providers": [...], "launch_edges": [...], "blind_spots": []}`.
  - `extract_compose(file_path: str, content: str) -> dict`:
    - Parses via `yaml_subset_core.parse_yaml_subset`.
    - For each service `<svc>` at `scope_id = f"compose:{file_path}#{svc}"`:
      - Extracts `environment` (mapping or `KEY=VAL` list) providers, `${VAR}` interpolation consumers, and `env_file` launch_edges (`dotenv:<path>` -> `scope_id`).
      - Extracts `command` / `entrypoint` into `launch_edges` (`repo_target` for script/module, `external_binary` for external binary).
    - Returns `{"consumers": [...], "providers": [...], "launch_edges": [...], "blind_spots": [...]}`.
