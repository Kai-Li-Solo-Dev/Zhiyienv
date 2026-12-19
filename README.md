# Zhiyienv v2.0.0

Execution-graph-aware, fail-closed environment variable contract checker (pure Python 3.11+ stdlib, zero external dependencies).

## What Changed in v2.0.0

- **Execution Graph (`execution_graph_core`)**: Replaces hardcoded file-type boundary tags and `child_process:` string hacks with a unified reachability graph derived from `launch_edges` (`repo_target`, `external_binary`, `dynamic_target`) across GitHub Actions, Docker Compose, Dockerfile, Python `subprocess`, JS/TS `spawn`/`execFile`, and Rust `Command::new`.
- **100% Read-Only `check` & `inventory`**: Zero files or directories are created in the target repository during `check` or `inventory`. `.zhiyienv/` holds only human-approved `decisions.json`.
- **Stateless Runtime Trace (`--trace`)**: Pass a `Zhiyiline` 8-field runtime trace JSON directly to `zhiyienv check --trace <bundle.json>` without stateful `.zhiyienv/ingested/` storage.
- **3 CLI Verbs**: `check`, `inventory`, `decide` (+ `--version`).

## Usage

```bash
# Read-only check (service mode blocks all undeclared reads; cli mode blocks required reads without defaults)
zhiyienv check . --mode service --json
zhiyienv check . --mode cli --trace trace.json --json

# Non-blocking read-only inventory
zhiyienv inventory . --json

# Record a human decision (requires interactive TTY)
zhiyienv decide <fact_id> --expr-hash <hash> --status external --reason "Injected by k8s"
```

## Architecture

- **Layer 0 (2 pure cores)**: `schema_core`, `rules_core`
- **Layer 1 (7 pure readers)**: `python_reader_core`, `js_ts_reader_core`, `rust_reader_core`, `dotenv_reader_core`, `yaml_subset_core`, `compose_dockerfile_reader_core`, `gha_reader_core`
- **Layer 2 (3 pure cores)**: `execution_graph_core`, `ledger_reconcile_core`, `report_core`
- **Layer 3 (3 thin I/O adapters)**: `walk_adapter.py`, `decide_store_adapter.py`, `cli.py`
