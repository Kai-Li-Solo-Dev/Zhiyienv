# Unit Spec: `execution_graph_core`

- **Module Path**: `zhiyienv/core/execution_graph_core.py`
- **Layer**: Layer 2 (Zero I/O, Pure Python 3.11+ stdlib `collections.deque`, `fnmatch.fnmatchcase`)
- **Dependencies**: `schema_core`, `rules_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-EGC-01 (Execution Graph & Reachability — `HD-V2-2`)**:
  - `build_execution_graph(consumers: list[dict], providers: list[dict], launch_edges: list[dict], scanned_files: list[str], spawn_boundaries: dict[str, str] | None = None) -> dict`:
    - Collects known scopes (`file:*`, `cargo_build:*`, `dotenv:*`, `compose:*`, `dockerfile:*`, `gha:*`, `call:*`).
    - Converts `spawn_boundaries` into synthetic `repo_target` edges (`inherits_env=True`).
    - Resolves `repo_target` (`repo:root` -> all `file:*` code scopes; `cargo_build` -> all `cargo_build:*` scopes; exact `scope_id`; normalized path; glob via `fnmatchcase`; Python dotted module path).
    - Tracks `external_binary` targets per scope and `owned_by_orch` for narrow orchestrator (`compose:`, `dockerfile:`, `gha:`) edges (`target_ref != "repo:root"`).
    - Applies implicit root entrypoint fallback (`root:app_runtime`) linking unwired root `.env*` scopes to unowned `file:*` code scopes when both sets are non-empty.
    - Runs cycle-safe BFS across `inherits_env=True` edges and returns `{"scope_providers", "provider_reached_consumers", "provider_external_targets", "implicit_root_active", "unresolved_edges"}`.
  - `provider_reaches_consumer(graph: dict, provider: dict, consumer: dict) -> bool`: checks if `consumer["fact_id"]` is in `graph["provider_reached_consumers"][provider["fact_id"]]`.
  - `scope_launches_external(graph: dict, scope_id: str) -> bool`: returns `True` iff any provider in `graph["scope_providers"][scope_id]` has a non-empty `provider_external_targets` list.
