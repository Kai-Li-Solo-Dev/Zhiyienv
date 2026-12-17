# Zhiyienv v2.0 — Structure Map (LOCKED KP1)

## §0 Usage

- **U1 (Job & Audience)**: Deterministic, zero-LLM environment-variable contract verifier for CI pipelines, local developers, and AI coding agents (`Zhiyi` bridge native). Answers one question reliably: *"Under the actual execution paths of this repo, is every env-var read declared where it runs, is every declaration actually consumed (by repo code or a launched external binary), and is every static blind spot explicitly surfaced?"*
- **U2 (CLI Surface — 3 Core Verbs + `--version`, 100% Read-Only `check`)**:
  - `zhiyienv check [repo] [--mode service|cli] [--trace <file.json>] [--json]` — read-only verification (**zero disk writes** to the target repo); exits `0` (clean), `1` (blocking drift / blind spot / stale decision), `2` (usage / config / legacy-file error), or `3` (corrupted ledger / coverage error).
  - `zhiyienv inventory [repo] [--json]` — read-only inventory of all consumers, providers, launch edges, and blind spots; exits `0` when config/state are valid.
  - `zhiyienv decide <fact_id> [repo] --status <status> --reason <reason> [--expr-hash <hash>] [--approver <name>] [--revoke] [--json]` — the **sole writer** of `.zhiyienv/decisions.json` (interactive TTY required).
  - `zhiyienv --version` — prints `zhiyienv 2.0.0`.
- **U3 (Scale Bounds — Single-Owner Constants in `schema_core`)**:
  - `MAX_WALKED_ENTRIES = 10_000`
  - `MAX_FILE_BYTES = 2 * 1024 * 1024` (2 MiB)
  - `SCHEMA_VERSION = "1.0.0"`, `ENVELOPE_SOURCE = "zhiyienv"`
  - Zero third-party runtime dependencies (`Python >= 3.11` stdlib only).
- **U4 (State & Config Footprint)**:
  - Repo config (optional, user-owned): `zhiyienv.toml` (supports both top-level keys and legacy `[zhiyienv]` section).
  - Tool state (human-owned, committed): **ONLY** `.zhiyienv/decisions.json`. Zero generated caches, zero `.zhiyienv/catalog.json`, zero `.zhiyienv/ingested/`.
- **U5 (Direct `Zhiyi` Interop)**:
  - Every `--json` output (including exit `0 / 1 / 2 / 3`) is a canonical `Zhiyi` `FactEnvelope` (`source`, `schema_version`, `checked_scope: list[str]`, `unchecked_scope: list[{item, reason}]`, `findings: list[{logical_id, summary, evidence: dict, confirmed_by, status}]`, plus `exit_status`, `verdicts`, `coverage`).

## §1 Reference Structure (Lessons from v0.3.1 & v1.0.0)

- **What v1.0.0 proved right**:
  - Stable line-independent `fact_id` + `expr_hash` + `decision_fp` integrity.
  - Mandatory residual-taint pass in readers (catching conditional `os.environ` aliases like `Zhiyi`'s `_config_mgr.py:193-194`).
  - Closed 5-bucket coverage conservation (`scanned + excluded + unsupported + parse_error + unreadable == total_walked_entries`) with 1-entry `.git/` pruning.
  - Flat scalar flow sequences & block scalars in `yaml_subset_core` (0 false positives on real GitHub Actions workflows).
- **What v1.0.0 got wrong (and v2.0 cuts/fixes)**:
  - **Hardcoded `boundary` file tags**: readers tagged Python/Rust/`.env` as `app_runtime` and workflows as `ci_workflow`, forcing ad-hoc `child_process:` string hacks and causing false `unused_declaration` / `missing_declaration` across real CI/Docker/build launch boundaries.
  - **Premature multi-contract DI framework**: 5 modules carried generic `policies[contract_kind]` callback dicts for a single `env_var` contract, creating cross-layer drift bugs.
  - **Stateful repo pollution**: `check` wrote `.zhiyienv/catalog.json` and `ingest` wrote `.zhiyienv/ingested/*.json`, dirtying scanned repos and adding 2 cores + 4 query subcommands unnecessary for small env-var payloads.

## §2 Current Structure (v1.0.0 Baseline)

- 19 pure cores (`schema_core`, `rules_core`, `intake_receiver_core`, `env_var_rules_core`, `env_var_policy_core`, 7 readers, `domain_types_core`, `coverage_gate_core`, `decision_ledger_core`, `reconcile_core`, `query_verify_core`, `report_render_core`, `pipeline_core`) + 4 thin adapters (`walk_adapter`, `store_adapter`, `decide_guard_adapter`, `cli`) + `SKILL.md`.
- 8 CLI commands (`check`, `inventory`, `packs`, `get`, `search`, `ingest`, `decide`, `verify-report`).

## §3 Target Structure (v2.0.0 — Direct, Stateless, Launch-Graph-Driven)

### Responsibility Boundary: 三段式二分法
1. **Inside System (12 Pure Cores + 3 Thin Layer 3 Modules)**: 100% deterministic extraction (`consumers`, `providers`, `launch_edges`, `blind_spots`), launch-graph reachability & external-binary resolution, coverage conservation, decision-ledger verification, and single-source `Zhiyi` `FactEnvelope` + compact text emission.
2. **Outside System — AI (`SKILL.md <= 30 lines`)**: Runs `zhiyienv check . --json` (read-only), optionally passes `--trace <file.json>` from `Zhiyiline`, proposes code/config fixes, and escalates policy decisions to the human. Never edits `.zhiyienv/decisions.json` or `zhiyienv.toml`.
3. **Outside System — Human**: Approves or revokes decisions via interactive TTY `zhiyienv decide` and protects `.zhiyienv/decisions.json` / `zhiyienv.toml` via `CODEOWNERS` + CI.

### Proposed Human Decisions (`HD-V2-1` ~ `HD-V2-4` — LOCKED)
1. **`HD-V2-1` (100% Read-Only `check` & Drop Catalog/Query Layer)**: Remove `.zhiyienv/catalog.json`, `domain_types_core`, `query_verify_core`, and CLI subcommands `packs`, `get`, `search`, `verify-report`. `check` and `inventory` never write to the target repo. `.zhiyienv/` holds **only** `.zhiyienv/decisions.json`. Legacy root files (`zhiyienv.decisions.json`, `.zhiyienv.json`) continue to fail closed with `exit 2`.
2. **`HD-V2-2` (Launch-Graph Boundary Model + Implicit Root Entrypoint)**: Replace hardcoded `boundary` matching and `child_process:` string prefixes with `execution_graph_core`. Every fact belongs to a concrete `scope_id` (e.g., `file:app.py`, `gha:ci.yml#job.test.step.2`, `compose:docker-compose.yml#web`, `dockerfile:Dockerfile`, `dotenv:.env`). Readers emit `launch_edges` (`repo_target`, `external_binary`, `dynamic_target`). A provider satisfies a consumer iff `provider.scope_id` reaches `consumer.scope_id` in the launch graph (including implicit root scope for unlaunched repo code + `.env` files, so simple `app.py + .env` repos work with zero config). A provider whose scope launches an `external_binary` (e.g. `gh`, `git`, `curl`, `cargo`, `pip`) is marked externally consumed (no false `unused_declaration`).
3. **`HD-V2-3` (Stateless `--trace` Replacing Stateful `ingest`)**: Replace `zhiyienv ingest` and `.zhiyienv/ingested/*.json` with a stateless `zhiyienv check --trace <bundle.json>` flag. Preserves the 8-field `Zhiyiline` record schema, `stdlib_or_runner` drop, `third_party_sdk` advisory-unless-`was_set` rule, and attaching `runtime_evidence[]` to matching static blind spots **without auto-clearing** them.
4. **`HD-V2-4` (2-Mode Contract & Bounded Shell Command Recognition)**: Support `--mode service` (all undeclared reads block) and `--mode cli` (only required reads without defaults block); `inventory` covers non-blocking overview (retiring `library` mode). In GitHub Actions `run:` scripts, recognize direct leading commands (`gh`, `git`, `pytest`, `python`, `python3`, `node`, `npm`, `cargo`, `docker`, `bwrap`, `zhiyi`, etc.) on non-control lines; if a step declares `env:` with an unrecognized or dynamic shell command, emit a `dynamic_launch_target` blind spot rather than guessing.

### Six Non-Overridable Invariants
1. **Zero Silent False Clean**: Every unconsumed env reference or dynamic launch target with `env:` emits a blocking `blind_spot`.
2. **Closed 5-Bucket Coverage Conservation**: `len(scanned) + len(excluded_dirs_files) + len(unsupported) + len(parse_error) + len(unreadable) == total_walked_entries`, with 1-entry directory pruning (`.git/` = 1 entry) and zero `.zhiyienv/` leakage.
3. **100% Read-Only Verification**: `check` and `inventory` perform zero writes on the scanned repo.
4. **Graph-Derived Boundary Soundness**: `provider` satisfies `consumer` solely via `execution_graph_core` reachability (never via file-type label collision); `runtime_evidence[]` never auto-clears static blind spots.
5. **Tamper-Evident Decision Ledger**: Every `.zhiyienv/decisions.json` entry is verified via `decision_fp` (`exit 3` on tamper/corruption), `expr_hash` (`stale_decision` on code drift), and existence (`orphan_fact_missing`).
6. **Single-Source `Zhiyi` `FactEnvelope`**: `report_core` is the sole producer of `FactEnvelope` JSON, verified directly against `Zhiyi`'s `fact_envelope_core.normalize_envelope` on every exit code (`0 / 1 / 2 / 3`).

### Concrete Seam Dry-Run (Real Multi-Runtime Repo)
1. `.github/workflows/ci.yml`:
   - Step 1 has `env: { GH_TOKEN: ${{ secrets.GITHUB_TOKEN }} }` + `run: gh pr view` → `gha_reader_core` emits provider `GH_TOKEN` at `gha:ci.yml#job.pr.step.0` + `launch_edge(source="gha:ci.yml#job.pr.step.0", target_kind="external_binary", target_ref="gh")`. `execution_graph_core` marks `GH_TOKEN` as **externally consumed** → **aligned (0 false `unused_declaration`)**.
   - Step 2 has `env: { DATABASE_URL: postgres://test }` + `run: pytest` → `launch_edge(target_kind="repo_target", target_ref="tests/")` reaches `app/db.py` (via root/test reachability) → `DATABASE_URL` satisfies `app/db.py`!
2. `docker-compose.yml`:
   - Service `worker` has `environment: { REDIS_URL: redis://... }` + `command: python worker.py` → `launch_edge(source="compose:docker-compose.yml#worker", target_kind="repo_target", target_ref="worker.py")`. `REDIS_URL` satisfies `worker.py` and does **not** falsely satisfy `api.py`.
3. `runner.py` calls `subprocess.run(["python3", "-m", "jobs.sync"], env=dict(os.environ, SYNC_KEY="1"))`:
   - `python_reader_core` emits provider `SYNC_KEY` + `launch_edge(source="call:runner.py:12", target_kind="repo_target", target_ref="jobs/sync.py")` → unified through the exact same `execution_graph_core` as CI and Compose!
4. Standalone repo with only `app.py` (`os.environ["PORT"]`) + `.env` (`PORT=8080`):
   - Neither is exclusively claimed by a narrow launcher → both sit in the **implicit root scope** (`root:app_runtime`) → `PORT` aligns cleanly with zero config!

## §3a Deliberately Accepted Trade-Offs

- **No multi-contract DI framework**: Direct `env_var` types until a genuine 2nd contract kind exists (Rule of Three).
- **No arbitrary bash/Makefile parser**: `run:` command recognition is intentionally bounded to direct leading commands; dynamic shell invocations fail closed as `dynamic_launch_target`.
- **No cross-repo or external-orchestrator graph**: Env vars injected purely by external Kubernetes/Terraform/cloud dashboards remain explicit via `zhiyienv decide --status external` (or `zhiyienv.toml` overrides).

## §4 Units (12 Pure Cores + 3 Thin Layer 3 Modules + `SKILL.md`)

All 12 pure cores obey strict `Zhiyi` KP1 → KP4 (`CC <= 6`, `nesting <= 3`, `lines <= 25`, `<= 350` lines/file, zero I/O, Python 3.11+ stdlib only); all 3 Layer 3 modules stay `<= 40` lines/fn, `<= 300` lines/file, zero business logic. Strict DAG (every unit depends only on lower-numbered units):

### Layer 0 — Primitives & Rules (2 cores)
1. **`schema_core`** (`zhiyienv/core/schema_core.py` | deps: none): Single-owner `U3` constants, `normalize_snippet`, `compute_fact_id`, `compute_expr_hash`, `compute_decision_fp`, builders for `consumer`, `provider`, `launch_edge`, `blind_spot`, `decision`, `verdict`.
2. **`rules_core`** (`zhiyienv/core/rules_core.py` | deps: `schema_core`): `zhiyienv.toml` validator (including `[zhiyienv]` compatibility & `mode`), `DEFAULT_EXCLUDE_DIRS`, `UNSUPPORTED_EXT_RULES`, legacy root file check, OS built-in & frontend-build key classification, known infra images, allowed decision statuses (`accepted`, `external`, `ignored_optional`, `assigned_boundary`).

### Layer 1 — Static Readers (7 cores, all emit `{consumers, providers, launch_edges, blind_spots}`)
3. **`python_reader_core`** (`zhiyienv/readers/python_reader_core.py` | deps: `schema_core`): AST extraction, alias fixpoint, literal-key write/delete recognition, `subprocess` → `launch_edges` + `providers`, residual taint pass.
4. **`js_ts_reader_core`** (`zhiyienv/readers/js_ts_reader_core.py` | deps: `schema_core`): `process.env` / `import.meta.env`, `spawn` → `launch_edges` + `providers`, residual taint pass.
5. **`rust_reader_core`** (`zhiyienv/readers/rust_reader_core.py` | deps: `schema_core`): `env::var` / `option_env!` / `env!`, `build.rs` scope (`cargo_build`), `Command::new` + `.env(...)` → `launch_edges` + `providers`, residual taint pass.
6. **`dotenv_reader_core`** (`zhiyienv/readers/dotenv_reader_core.py` | deps: `schema_core`): `.env*` parser, `${VAR}` substitution detection, dev-override classification.
7. **`yaml_subset_core`** (`zhiyienv/readers/yaml_subset_core.py` | deps: `schema_core`): Fail-closed YAML subset parser supporting flat scalar flow sequences (`[main]`) and block scalars (`run: |`).
8. **`compose_dockerfile_reader_core`** (`zhiyienv/readers/compose_dockerfile_reader_core.py` | deps: `schema_core`, `yaml_subset_core`): `Dockerfile` (`ENV`/`ARG` + `CMD`/`ENTRYPOINT` → `launch_edges`) and `docker-compose.yml` (`environment`/`env_file` + `command`/`entrypoint` → `launch_edges`).
9. **`gha_reader_core`** (`zhiyienv/readers/gha_reader_core.py` | deps: `schema_core`, `yaml_subset_core`): GitHub Actions `workflow`/`job`/`step` `env:` + `${{ secrets.* / vars.* }}` + bounded `run:` / `uses:` → `launch_edges`.

### Layer 2 — Execution Graph, Ledger, Reconciliation & Report (3 cores)
10. **`execution_graph_core`** (`zhiyienv/core/execution_graph_core.py` | deps: `schema_core`, `rules_core`): Builds directed scope/launch graph from `launch_edges`, applies `inherits_env` transitivity + implicit root entrypoint fallback, resolves `provider_reaches_consumer(provider, consumer)` and `scope_launches_external(scope_id)`.
11. **`ledger_reconcile_core`** (`zhiyienv/core/ledger_reconcile_core.py` | deps: `schema_core`, `rules_core`, `execution_graph_core`): Closed 5-bucket coverage conservation check, `decision_fp` ledger verification + stale/orphan detection, optional `--trace` 8-field filtering & `runtime_evidence[]` attachment (never auto-clearing blind spots), graph-based consumer/provider matching, `service`/`cli` mode rules, blind-spot-safe `unused_declaration` downgrade.
12. **`report_core`** (`zhiyienv/core/report_core.py` | deps: `schema_core`): **Sole** `Zhiyi`-compatible `FactEnvelope` JSON renderer (for exits `0 / 1 / 2 / 3`) + single-truth compact human text renderer (`Coverage:` counts only).

### Layer 3 — Thin I/O Shell (3 modules, `<= 40` lines/fn, `<= 300` lines/file)
13. **`walk_adapter`** (`zhiyienv/adapters/walk_adapter.py`): Read-only filesystem walk, 1-entry directory pruning, legacy root file detection, 2 MiB / symlink / binary guards.
14. **`decide_store_adapter`** (`zhiyienv/adapters/decide_store_adapter.py`): Reads `zhiyienv.toml` and optional `--trace` JSON; read-only `.zhiyienv/decisions.json` load; interactive TTY guard + atomic writer for `decide` / `--revoke`.
15. **`cli`** (`zhiyienv/cli.py`): Thin CLI entrypoint exposing `check`, `inventory`, `decide`, `--version` (zero disk writes on `check`/`inventory`).

### Layer 4 — AI Operating Contract
16. **`SKILL.md`** (`<= 30` lines): Concise AI contract for read-only `check --json`, optional `--trace`, and human-only `decide`.

### Mandatory 10-Case Golden Test Matrix (KP4 & `acceptance.json`)
1. **GHA `env:` + `run: gh ...`** → `launch_edge(external_binary:gh)` → 0 false `unused_declaration`.
2. **GHA `env: { DB_URL }` + `run: pytest`** → `launch_edge(repo_target)` reaches Python consumer → aligned.
3. **Compose `command: python worker.py` + `environment: { REDIS_URL }`** → satisfies `worker.py` ONLY, does NOT satisfy `api.py`.
4. **Python `subprocess.run(["python3", "-m", "pkg"], env=dict(os.environ, K="1"))`** → unified `launch_edge` satisfies `pkg` ONLY; indirect `env=my_env` emits `indirect_spawn_env`.
5. **Rust `build.rs` vs `src/main.rs`** → `cargo_build` scope isolated from `app_runtime`.
6. **Standalone `app.py` + `.env` (no CI/Compose)** → implicit root scope aligns with zero config.
7. **Real `Zhiyi` repo oracle**: `_config_mgr.py` lines 193–194 caught, `.git/` = 1 entry, `ci.yml` / `publish.yml` = 0 false blind spots, `zhiyienv_bridge.run_zhiyienv` = 0 `schema_incompatible`.
8. **100% Read-Only `check`**: running `zhiyienv check .` creates **0 files/dirs** in target repo.
9. **Stateless `--trace`**: attaches `runtime_evidence[]` to matching static blind spot without auto-clearing; leaves 0 files in `.zhiyienv/`.
10. **Modes & Fail-Closed Errors**: `service` blocks optional reads with defaults, `cli` allows them; legacy root files / non-TTY `decide` → `exit 2` valid `FactEnvelope`; tampered `decision_fp` → `exit 3` valid `FactEnvelope`.
