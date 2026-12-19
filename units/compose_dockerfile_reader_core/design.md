# Design: `compose_dockerfile_reader_core`

- **Module**: `zhiyienv/readers/compose_dockerfile_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib: `json`, `re`, `shlex`)
- **Dependencies**: `zhiyienv.core.schema_core`, `zhiyienv.readers.yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Extraction Rules (`SPEC-CDR-01`)
1. `extract_dockerfile(file_path, content)`:
   - Joins backslash-continued lines preserving 1-based start line. `scope_id = f"dockerfile:{file_path}"`, `enclosing_qualname = "dockerfile"`.
   - `ARG` -> `make_provider(..., kind="dockerfile_arg")`, `ENV` -> `make_provider(..., kind="dockerfile_env")`.
   - `CMD`/`ENTRYPOINT` -> `make_launch_edge(source_scope=scope_id, target_kind=..., target_ref=..., inherits_env=True)`.
2. `extract_compose(file_path, content)`:
   - Calls `parse_yaml_subset(content, file_path, scope_id=f"compose:{file_path}")` and propagates `blind_spots`.
   - For each service `<svc>` (`scope_id = f"compose:{file_path}#{svc}"`, `enclosing_qualname = f"service.{svc}"`):
     - `environment` dict/list -> `make_provider(..., kind="compose_environment")` (bare list item also emits `compose_passthrough` consumer).
     - `${VAR}` / `${VAR:-default}` interpolations -> `make_consumer(..., kind="compose_interpolation")`.
     - `env_file` -> `make_launch_edge(source_scope=f"dotenv:{norm_path}", target_kind="repo_target", target_ref=scope_id, inherits_env=True)`.
     - `command` / `entrypoint` -> `make_launch_edge(source_scope=scope_id, target_kind=..., target_ref=..., inherits_env=True)`.
