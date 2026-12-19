# Zhiyienv

Deterministic, zero-LLM environment-variable & boundary contract verifier for Python, JS/TS, Rust, `.env`, Dockerfile, Docker Compose, and GitHub Actions workflows. Built with pure Python 3.11+ stdlib (zero third-party runtime dependencies).

## Quick Start

```bash
pip install -e .

zhiyienv check .                      # strict service mode (default)
zhiyienv check . --mode cli           # allow optional env vars with defaults (for CLI/libraries)
zhiyienv check . --mode library       # advisory mode for reusable libraries
zhiyienv check . --json               # Zhiyi-compatible FactEnvelope JSON + <= 4 KB Domain Type packs
zhiyienv inventory . --json           # full inventory (always exit 0 when config/state valid)
zhiyienv packs . --json               # read top-level <= 4 KB Domain Type packs
zhiyienv get boundary_consumers . --filter key=PORT --json
zhiyienv search SECRET . --json
zhiyienv ingest runtime_bundle.json . --json
zhiyienv decide <fact_id> . --status accepted --reason "documented"
zhiyienv verify-report report.md . --json
```

## Configuration (`zhiyienv.toml`)

Supports both v1.0 top-level keys and legacy `[zhiyienv]` sections:

```toml
[zhiyienv]
exclude_dirs = ["units", "tests"]
mode = "cli" # "service" (default) | "cli" | "library"

[contracts.env_var]
strict_test_env = false
strict_third_party_env = false
```

All tool-owned state lives under `.zhiyienv/` (`.zhiyienv/catalog.json`, `.zhiyienv/decisions.json`, `.zhiyienv/ingested/*.json`). Add `.zhiyienv/` to `.gitignore` (except `.zhiyienv/decisions.json` when committing human approvals).

## Exit Codes

- `0`: Clean (or `inventory` completed).
- `1`: Blocking drift, unresolved blind spot, stale decision, or ungrounded citation (`verify-report`).
- `2`: Usage, config, legacy root state file (`HD-ENV-1`), or non-TTY `decide` (`HD-ENV-3`) error.
- `3`: Corrupted decision ledger (`decision_fp` mismatch) or coverage conservation error.

Under `--json`, **every** exit code (`0`, `1`, `2`, `3`) emits a valid `Zhiyi` `FactEnvelope` JSON object on stdout.

## Architecture

Zhiyienv v1.0 is structured as a strict 5-layer DAG:

- **Layer 0 (Pure Primitives)**: `zhiyienv/core/schema_core.py`, `zhiyienv/core/rules_core.py`
- **Layer 0.5 (Universal Data Receiver)**: `zhiyienv/core/intake_receiver_core.py`
- **Layer 1 (Env-Var Policy & Readers)**:
  - `zhiyienv/policies/env_var_rules_core.py`, `zhiyienv/policies/env_var_policy_core.py`
  - `zhiyienv/readers/python_reader_core.py`, `zhiyienv/readers/js_ts_reader_core.py`, `zhiyienv/readers/rust_reader_core.py`
  - `zhiyienv/readers/yaml_subset_core.py`, `zhiyienv/readers/dotenv_reader_core.py`, `zhiyienv/readers/docker_compose_reader_core.py`, `zhiyienv/readers/gha_reader_core.py`
- **Layer 2 (Contract-Kind-Agnostic Engine)**: `zhiyienv/core/domain_types_core.py`, `zhiyienv/core/coverage_gate_core.py`, `zhiyienv/core/decision_ledger_core.py`, `zhiyienv/core/reconcile_core.py`, `zhiyienv/core/query_verify_core.py`, `zhiyienv/core/report_render_core.py`, `zhiyienv/core/pipeline_core.py`
- **Layer 3 (Thin I/O Adapters & CLI)**: `zhiyienv/adapters/walk_adapter.py`, `zhiyienv/adapters/store_adapter.py`, `zhiyienv/adapters/decide_guard_adapter.py`, `zhiyienv/cli.py`
- **Layer 4 (AI Operating Contract)**: `SKILL.md`
