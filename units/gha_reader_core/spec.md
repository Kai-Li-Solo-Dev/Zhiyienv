# Unit Spec: `gha_reader_core`

- **Module Path**: `zhiyienv/readers/gha_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`, `yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-GHA-01 (GHA Workflow Env Hierarchy & Bounded `run:` Launch Edges — `HD-V2-4`)**:
  - `extract_gha_workflow(file_path: str, content: str) -> dict`:
    - Parses via `yaml_subset_core.parse_yaml_subset`.
    - Scope hierarchy with inheritance `launch_edges` (`inherits_env=True`):
      - `gha:{file_path}#workflow` -> `gha:{file_path}#job.{job}` -> `gha:{file_path}#job.{job}.step.{idx}`.
    - Extracts `env:` providers at workflow, job, and step scopes; extracts `${{ secrets.K }}` / `${{ vars.K }}` consumers.
    - For each step with `uses:`: emits `launch_edge(target_kind="external_binary", target_ref=uses_action)`.
    - For each step with `run:`: extracts direct leading commands on non-control shell lines:
      - `python` / `python3` `<script>` or `-m <pkg>` -> `launch_edge(target_kind="repo_target", target_ref=<script_or_pkg>)`
      - `pytest` / `unittest` -> `launch_edge(target_kind="repo_target", target_ref="repo:root")`
      - `cargo build`/`test`/`run` -> `launch_edge(target_kind="repo_target", target_ref="cargo_build")` + `external_binary:cargo`
      - Known external binaries (`gh`, `git`, `curl`, `docker`, `pip`, `npm`, `node`, `zhiyi`, etc.) -> `launch_edge(target_kind="external_binary", target_ref=<cmd>)`
      - If a step has `env:` and `run:` contains NO recognized command (or starts with `$var` dynamic command), emit `blind_spot` (`dynamic_launch_target`).
    - Returns `{"consumers": [...], "providers": [...], "launch_edges": [...], "blind_spots": [...]}`.
