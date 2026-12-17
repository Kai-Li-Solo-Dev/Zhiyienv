# Zhiyienv v1.0 Structure Map

> **One-Line Positioning**: Deterministic, zero-LLM, fail-closed static reporter and exit-code checker of the **Repo ↔ Runtime/Deployment Boundary** (`Code ↔ Process-Spawn ↔ Config/Deploy/CI`).
>
> **Core Strategy**: Lock a `contract_kind`-agnostic Boundary Contract core on day one (claiming Layers A + B so no 5th companion tool is ever needed); ship **M1 (`contract_kind = "env_var"`)** to a verifiable fail-closed bar: *every env reference in supported code and config files is either statically proven or emitted as a `boundary_blind_spot` (zero silent false clean)*. Any future repo-static deployment contract (`config_key`, `port`, `mount_path`, `cli_bin`) plugs in as a Layer 1 extractor + `ContractKindPolicy` injected from Layer 3 (`cli.py`) with **zero edits to Layer 0, Layer 0.5, or Layer 2**.
>
> **Zhiyi Bridge Contract**: `zhiyienv check --json` emits a valid `Zhiyi` `FactEnvelope` (`source="zhiyienv"`, `schema_version="1.0.0"`, `checked_scope`, `unchecked_scope`, `findings[]` with `logical_id`/`summary`/`evidence`/`confirmed_by`/`status`) plus `zhiyienv` extension fields (`exit_status`, `packs`, `verdicts`, `coverage`). Under `--json`, **exit `2` and `3` MUST also emit a valid `FactEnvelope` JSON on stdout** with the error recorded in `unchecked_scope` (`findings=[]`) so `Zhiyi`'s `run_tool_bridge` never degrades structured errors to `invalid_json`.

---

## 0. Usage

- **U1 Who / when**:
  1. **Human developer / maintainer** (solo or team, 1–20): after editing application code, `.env*`, `Dockerfile*`, `compose*.yml`, or `.github/workflows/*.yml`, and before committing, opening a PR, or deploying (locally or in CI), to verify which boundary contracts are provably aligned, which drifted, and what the tool could not check—without running the app or touching production secrets.
  2. **AI coding agent**: via a short `SKILL.md`, `Zhiyi`'s `zhiyienv_bridge.py`, or `Zhiyimap`'s `env_vars_type`, needing deterministic, bounded (`<= 4 KB` per Type) ground-truth boundary facts and verifiable `[type:fact_id]` citations before handing work back.
- **U2 With what**:
  - Pure Python 3.11+ stdlib CLI (`dependencies = []`, zero LLM):
    - `zhiyienv check <repo> [--mode service|cli|library] [--ingest <file>] [--json] [--filter key=value ...]`
    - `zhiyienv inventory <repo> [--json] [--filter key=value ...]`
    - `zhiyienv packs <repo> [--json]`
    - `zhiyienv get <repo> <type> [--json] [--filter key=value ...]`
    - `zhiyienv search <repo> <query> [--json] [--filter key=value ...]`
    - `zhiyienv ingest <repo> <file> | --clear [source_name] [--json]`
    - `zhiyienv decide <repo> <fact_id> <status> --reason <text> | --revoke <fact_id>` (interactive TTY required)
    - `zhiyienv verify-report <repo> <report_file> [--json]`
  - User configuration lives at repo root `zhiyienv.toml`. All tool-owned state lives strictly under `.zhiyienv/` (`.zhiyienv/catalog.json`, `.zhiyienv/decisions.json`, `.zhiyienv/ingested/<source_name>.json`).
  - Outputs: concise human text, `Zhiyi`-compliant `FactEnvelope` JSON (`--json`), and deterministic exit codes `0 / 1 / 2 / 3`.
- **U3 Scale and bounds (single owner: `schema_core`, no duplicated literals)**:
  - `MAX_WALKED_ENTRIES = 10_000` walked entries per run (typical repo: 10–2,000 files; excluded directories such as `.git/` or `node_modules/` count as **1** pruned entry, not N child files).
  - `MAX_FILE_BYTES = 2 * 1024 * 1024` (2 MiB) per file; oversized or binary (null-byte) files land in `boundary_coverage.unreadable` without crashing.
  - `MAX_PACK_BYTES = 4096` bytes serialized UTF-8 per Domain Type `pack`, with `MAX_PACK_LIST_ITEMS = 10` (`K <= 10` per list field + exact `shown/total`), matching `Zhiyimap v3`.
  - M1 supported file types: Python (`.py`), JS/TS (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`), Rust (`.rs`), `.env*`, `Dockerfile*`, `compose*.yml`/`.yaml` (`docker-compose*.yml`/`.yaml`), `.github/workflows/*.yml`/`.yaml`. All other recognized code/infra files (e.g. `.sh`, `.go`, `*.tf`, `k8s/**`) land in `boundary_coverage.unsupported`.
- **U4 What users & AI value (ranked)**:
  1. **Zero silent false clean**: every env reference in supported code/config is either statically proven or emitted as a `boundary_blind_spot`; every walked path is accounted for in closed coverage.
  2. **Single-truth counts**: human summary, JSON verdicts, `4 KB` packs, and exit code derive from one canonical deduplicated verdict list.
  3. **Verifiable, line-shift-stable facts**: `fact_id` (scoped logical identity) is separated from `expr_hash` (content hash); inserting lines never breaks decisions, while changing expressions deterministically marks them `stale`.
  4. **Human policy separated from facts**: decisions live in `.zhiyienv/decisions.json` with tamper-evident `decision_fp` and auto-stale/orphan detection, without mutating facts or source files.
  5. **Fast, deterministic, zero-setup**: pure stdlib, millisecond local scans, byte-deterministic outputs.
- **U5 Out of scope & 4-Companion Ecosystem Partition**:
  - **`Zhiyimap v3`** owns wide static codebase indexing (11 Domain Types, zero verdicts). When `zhiyienv` is installed, `Zhiyimap`'s `env_vars_type` calls `zhiyienv inventory --json` and projects `env_var` outputs into its single `<= 4096 B` `env_vars` envelope.
  - **`Zhiyilink v0.2`** owns static Markdown/TOML spec ↔ code drift (`core_verdict`), explicitly excluding env/deployment config drift.
  - **`pytest` + `Zhiyiline v1.0`** own test execution, causal line coverage, and runtime `os._Environ` tracing (`environ_patch_adapter`). `Zhiyiline` feeds runtime `env_reads` into `zhiyienv ingest` to attach concrete runtime evidence to matching static blind spots and surface active third-party SDK reads without `zhiyienv` ever executing code.
  - **`Zhiyienv v1.0`** permanently claims the remaining **Repo ↔ Runtime/Deployment Boundary**:
    - **Layer A (M1 — Shipped Complete)**: `contract_kind = "env_var"` across `Code ↔ Process-Spawn ↔ Config/Deploy/CI`.
    - **Layer B (Future M2+ — Zero-Core-Change Plugins)**: Repo-static `config_key`, `port`, `mount_path`, `cli_bin` via Layer 1 extractors + `ContractKindPolicy`.
    - **Layer C (Permanently Out of Scope)**: Live external cloud/cluster/OS state (AWS Secrets Manager, live K8s ConfigMaps, Cloudflare Dashboard, host `PATH`/permissions).
  - **Explicitly Out of Scope** (disclosed in `unchecked_scope`): executing user code, booting containers, network/cloud API calls, reading live production secrets, static scanning of `site-packages/` or `node_modules/`, whole-program cross-file dataflow or dynamic reflection (`importlib.import_module("os")`, `ctypes`, compiled `.so`/`.pyd`), runtime value type/format validation (`PORT="abc"`), and any LLM call inside `zhiyienv`.

---

## 1. Reference Structure

| Need | Reference Studied | What We Adopt | What We Omit / Replace |
|---|---|---|---|
| Env boundary taxonomy & `.env`/`${VAR}` parsing | **`zhiyienv v0.3.1`** & **`dotenv-linter`** | Quote-aware `.env*` & `${VAR:-default}` extraction, multi-stage `Dockerfile*`, `compose*.yml` infra-image attribution, Python `BaseSettings` AST extraction. | v0.3.1's positive-only AST whitelist (caused silent false clean), flat root state files, sequential line-sensitive IDs, and dual-channel parse-error counting. |
| Bounded AI-first `4 KB` packs & top-down receiver | **`Zhiyimap v3`** | Single Layer 0.5 `intake_receiver_core`, 4 self-contained Domain Type envelopes (`{type, status, provider, unchecked, pack, facts}` with `pack <= 4096 B`, `K <= 10`), two-level `packs` + `get`/`search`, format-agnostic `[type:fact_id]` `verify-report`. | `Zhiyimap`'s fact-only non-blocking role (`Zhiyienv` owns deterministic verdicts + exit codes). |
| Closed coverage, logical identity & fail-closed verdicts | **`Zhiyilink v0.2`** | Closed disjoint coverage conservation pre-gate, strict separation of logical identity (`Part.id`) vs content hash (`norm_hash`), fail-closed `zhiyienv.toml` schema validation, symlink/binary/oversized guards. | Rust-only single binary (M1 stays pure Python 3.11+ stdlib for zero-build distribution alongside `Zhiyi` and `Zhiyimap`). |
| Harness bridge & complexity discipline | **`Zhiyi v0.2.1+`** | Native `FactEnvelope` (`source="zhiyienv"`, `schema_version="1.0.0"`, `_VALID_STATUSES = {"open", "confirmed", "rejected", "needs-info"}`), `exit 0/1/2/3`, pure cores `CC <= 6 / nesting <= 3 / lines <= 25`. | Any LLM call or interactive prompt inside pure cores. |

---

## 2. Current Structure

- **Oracle Baseline (`zhiyienv v0.3.1`, frozen untouched as behavioral oracle)** exposed 6 field failures when replayed on real repos (including `Zhiyi` itself, recorded in `acceptance.json`):
  1. **Silent false clean on conditional aliases**: `Zhiyi`'s `zhiyi/runner/_config_mgr.py:191` (`env_map = env if env is not None else os.environ`) produced `0` reads and `0` blind spots because v0.3.1 only matched a positive AST whitelist.
  2. **Subprocess injections misflagged**: `dict(os.environ, K=v)` and `{**os.environ, K: v}` were misflagged as blind spots instead of first-class `boundary_providers` with strict target scoping.
  3. **Inconsistent counts & double counting**: summary reported `84` undecided while JSON had `33`, and `22` parse errors were double-counted to `44` across two channels.
  4. **Directory noise in coverage**: `.git/` emitted `54` individual excluded file entries instead of `1` pruned directory entry.
  5. **Fragile IDs**: inserting a line shifted sequential IDs and broke human decisions.
  6. **Unsecured legacy state**: root `zhiyienv.decisions.json` lacked `approver`, `decision_fp`, and orphan detection.
- **v1.0 Workspace State**: Clean-slate Python package initialized with `zhiyi init` (`target_src_root = "zhiyienv/core"`), `HD-ENV-1` ~ `HD-ENV-4` signed in `.zhiyi/decisions.json`, product-level `acceptance.json` recorded, `bwrap` sandbox verified by `zhiyi doctor`. No product code implemented yet.

---

## 3. Target Structure

### Responsibility Boundary: 三段式二分法 (System vs. AI Skill vs. Human)
1. **Inside System (Zero-LLM Pure Cores + Thin Adapters)**: 100% deterministic extraction, residual-taint / unsupported-YAML blind-spot detection, closed coverage accounting, MECE boundary reconciliation, fingerprint-verified decision overlay, `4 KB` pack materialization, `[type:fact_id]` citation verification, and `FactEnvelope` + exit-code (`0/1/2/3`) emission.
2. **Outside System — AI (via `SKILL.md`)**: Reading top-level `packs` first, drilling up via `get`/`search`, ingesting `Zhiyiline` runtime `env_reads`, proposing code/config fixes, citing every claim as `[type:fact_id]`, and escalating policy decisions to the human. AI never edits `.zhiyienv/**` or `zhiyienv.toml` directly.
3. **Outside System — Human**: Recording or revoking policy decisions via interactive `zhiyienv decide` (including confirming blind spots with attached `runtime_evidence[]` or revoking orphans), and enforcing `.zhiyienv/decisions.json` / `zhiyienv.toml` review via `CODEOWNERS` + CI.

### Signed Human Decisions (`HD-ENV-1` ~ `HD-ENV-4` — LOCKED)
1. **`HD-ENV-1` (Unified State Directory & Clean Legacy Break)**: All tool-owned state lives strictly under `.zhiyienv/` (`.zhiyienv/catalog.json`, `.zhiyienv/decisions.json`, `.zhiyienv/ingested/*.json`); user config lives at `zhiyienv.toml`. Detecting a legacy root `zhiyienv.decisions.json` or `.zhiyienv.json` fails closed with **exit `2`** and instructs the user to delete the legacy root file and re-run `zhiyienv decide` (never auto-migrating v0.3.1 files lacking `approver`, `decision_fp`, and v1.0 `fact_id`).
2. **`HD-ENV-2` (`code_spawn` Strict Boundary Propagation & External Process Handling)**: Subprocess env injections (`dict(os.environ, K=v)`, `{**os.environ, K: v}`, `spawn(..., { env })`, `Command::env`) NEVER auto-satisfy unrelated `app_runtime` consumers:
   - Explicit override in `zhiyienv.toml` `[contracts.env_var.spawn_boundaries]` takes precedence; targets accept a single repo path, a **list of paths**, **glob patterns** (e.g. `["scripts/*.py"]`), a named boundary, or `{ external = true }`.
   - Interpreter-wrapped argv normalization: when `argv[0]` is a known runtime interpreter (`python`, `python3`, `sys.executable`, `node`, `sh`, `bash`), skip leading flags (`-u`, `-B`, etc.) and resolve either (a) the first literal script path, or (b) **`-m <pkg>` module form** mapped to `<pkg_relpath>`.
   - Repo-internal literal target -> `boundary = "child_process:<relpath_or_glob>"`, which satisfies `app_runtime` consumers **strictly where `consumer.file` matches `<relpath_or_glob>`**.
   - External command outside repo (e.g., `git`, `cargo`, `bwrap`) -> `boundary = "external_process"` (disclosed in `inventory` & `unchecked_scope`, exempt from `unused_declaration`, never satisfies `app_runtime`).
   - Dynamic/non-literal unconfigured argv target OR env dict stored in a variable across unmodeled single-file dataflow -> `boundary_blind_spot` (`dynamic_spawn_target` / `indirect_spawn_env`).
3. **`HD-ENV-3` (TTY Speed Bump & CI Governance for `decisions.json`)**: `zhiyienv decide` (and `--revoke <fact_id>`) requires an interactive TTY via `decide_guard_adapter` (the sole writer of `.zhiyienv/decisions.json`). `approver` defaults from `git config user.name` -> `$USER` -> required non-empty prompt; `decision_fp = sha256(canonical_json({fact_id, expr_hash, status, reason, approver, created_at}))[:16]` (sorted keys, UTF-8, `separators=(",", ":")`). TTY is a **speed bump** (bypassable via `script -c`/PTY); real tamper resistance comes from `Zhiyi`'s guard hook + `CODEOWNERS` + CI rejecting unreviewed `.zhiyienv/decisions.json` / `zhiyienv.toml` diffs.
4. **`HD-ENV-4` (`Zhiyiline` Runtime `env_reads` Evidence Attachment & Scope Filtering)**:
   - Every record in an `ingest` bundle for `contract_kind="env_var"` MUST carry 8 fields: `key`, `op` (`get | getitem | contains | pop | iter`), `had_default: bool`, `was_set: bool`, `caller_scope` (`app | third_party_sdk | test | stdlib_or_runner`), `caller_file`, `caller_qualname`, `line`.
   - `env_var_policy_core.filter_ingest_record` drops `stdlib_or_runner` before promotion.
   - **Static Blind-Spot Evidence Attachment (Zero Contradiction with Invariant 5)**: Runtime traces always have `residual_taint_checked = false`, so they **never auto-clear** a static `boundary_blind_spot`. When a runtime record's `(caller_file, caller_qualname)` matches an existing static `boundary_blind_spot`, `env_var_policy_core` attaches the observed `{key, op, was_set, source_name}` entry to `blind_spot.runtime_evidence[]` so a human can confirm it in one `zhiyienv decide` step.
   - **Blocking Scope**: `os_builtin` (`PATH`, `HOME`, `TERM`, `TZ`, `LC_*`, `VIRTUAL_ENV`, `NO_COLOR`, `XDG_*`, `HTTP_PROXY`) and `test` reads are exempt from `missing_declaration` blocking by default (`strict_test_env = true` opts `test` in). **`third_party_sdk` reads are advisory by default** (`exit 0`) and block (`exit 1`) **only when `was_set = true`** OR `[contracts.env_var].strict_third_party_env = true`. `app`-scoped non-builtin runtime reads participate as blocking `boundary_consumers` (`origin="runtime_observed"`).

### Six Non-Overridable Invariants
1. **Residual-Taint Fail-Closed Floor on Both Code AND Config**:
   - Every code extractor runs a **residual taint pass** after positive extraction (including `IfExp`, `BoolOp`, default-arg, walrus `:=`, and chained aliases), emitting a `boundary_blind_spot` for any unconsumed reference to `os.environ`, `os.getenv`, `process.env`, `import.meta.env`, or `std::env::var*`.
   - `yaml_subset_core` enforces the same floor on config: anchors `&`, aliases `*`, merge keys `<<`, flow mappings `{...}` / flow sequences `[...]`, block scalars `|`/`>` containing `${{ }}` or `export`, and multi-document `---` MUST emit `boundary_blind_spot` (`yaml_unsupported_construct`) with file + line.
2. **Closed Single-Channel Coverage Accounting**:
   - `coverage_gate_core` enforces `len(scanned) + len(excluded_dirs_files) + len(unsupported) + len(parse_error) + len(unreadable) == total_walked_entries` across **5 strictly disjoint buckets** (`parse_error` files never appear in `scanned`; mismatch -> **`exit 3` `system_error`**).
   - File-level failures live strictly in `boundary_coverage` (never duplicated into `undecided` + `partial_parse`).
   - Human summary counts, JSON arrays, `4 KB` pack, and exit code derive from **one single canonical deduplicated verdict list**.
3. **Scoped Identity Separated from Content Hash + Orphan Detection**:
   - `fact_id = sha1(f"{type}|{contract_kind}|{file}|{enclosing_qualname}|{kind}|{key}")[:12]` (local within-scope ordinal `#N` ONLY when the exact 6-tuple repeats inside the same `enclosing_qualname`).
   - `expr_hash = sha1(norm_snippet)[:12]` stored separately on both `BoundaryFact` and `Decision`. Same `fact_id` + changed `expr_hash` -> `stale`.
   - Unmatched `fact_id` in `.zhiyienv/decisions.json` (e.g. renamed function or moved/deleted file) -> surfaced in `stale_decisions` (`stale_reason="orphan_fact_missing"`, blocking `exit 1` until `zhiyienv decide --revoke <fact_id>`).
   - `norm_snippet`: `ast.unparse(node)` for Python; collapsed single-space stripped text for JS/TS, Rust, Config; `f"runtime:{caller_scope}:{op}:{key}"` for standalone runtime-observed facts.
   - `enclosing_qualname`: `<module>` / `Class.method` / `func` (code); `dotenv:<section|root>` (`.env*`); `stage:<name_or_index>` (`Dockerfile*`); `services.<svc>` (`compose*.yml`); `jobs.<job>.steps.<idx>` / `workflow.env` (GHA); `f"{caller_scope}:{caller_qualname}"` (`runtime_observed`). Physical `line` is display/evidence metadata only.
4. **First-Class `boundary_providers`, Blind-Spot-Safe Reconciliation & `ContractKindPolicy` Separation**:
   - Layer 0, Layer 0.5, and Layer 2 contain **zero `env_var`-specific logic** and **never import Layer 1**.
   - **Blind-Spot-Safe `unused_declaration`**: When any unresolved `boundary_blind_spot` exists in the same boundary/scope, `unused_declaration` verdicts in that scope downgrade to **advisory (`exit 0`)** citing the unresolved blind spot(s).
   - **`--mode` Semantics (`service | cli | library`, owned by `env_var_policy_core`)**:
     - `service` (default): required read (`had_default=False`) without declaration -> `missing_declaration` (`exit 1`); defaulted read without declaration -> advisory (`exit 0`); conflicting defaults -> `default_conflict` (`exit 1`).
     - `cli`: required read without declaration -> `missing_declaration` (`exit 1`); defaulted read without declaration -> allowed silently (`exit 0`); `default_conflict` / `boundary_mismatch` -> `exit 1`.
     - `library`: required read without declaration -> advisory (`exit 0`, host app owns deployment declarations); `default_conflict`, `boundary_mismatch`, and unresolved `boundary_blind_spot` -> `exit 1`.
   - Pure pass-through copies (`dict(os.environ)` with no read/mutation) -> safe `passthrough` (no consumer/provider/blind spot).
5. **Untouched Per-Type `4 KB pack` + Strict External `ingest` Persistence**:
   - `domain_types_core` materializes 4 Domain Types (`boundary_consumers`, `boundary_providers`, `boundary_blind_spots`, `boundary_coverage`), each enforcing `pack <= 4096 bytes` and `K <= 10` per list field + exact `shown/total`.
   - Priority order in `check` pack: `1. drift -> 2. stale_decisions (incl. orphans) -> 3. grouped blind_spots by (contract_kind / language / rule)` with exact `zhiyienv get` / `search` drill-down commands.
   - `intake_receiver_core` validates the ingest envelope (`contract_kind`, `source_name`, `residual_taint_checked: bool`, `records[]`) and delegates record validation/filtering to `ContractKindPolicy.filter_ingest_record`; if `residual_taint_checked` is `false`/missing, facts merge **without** clearing `unchecked`. Persisted bundles live in `.zhiyienv/ingested/<source_name>.json` (atomically replaced on re-ingest, auto-loaded by `check`, cleared via `ingest --clear [source_name]`).
6. **Zhiyi Complexity & Purity Discipline**:
   - Layer 0 / 0.5 / 1 / 2 pure cores: zero I/O, pure Python 3.11+ stdlib, `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines/file.
   - Layer 3 thin adapters & CLI: `<= 40` lines/fn, `<= 300` lines/file, zero business/reconciliation logic.

### `Verdict` -> `FactEnvelope.findings[]` Mapping & Exit-Code Precedence (`3 > 2 > 1 > 0`)
- `logical_id` = `fact_id`
- `confirmed_by`: `"rule"` for deterministic drift & stale/orphan decisions; `"unchecked"` for `boundary_blind_spot` and `parse_error`.
- `status` (strictly within `Zhiyi` `_VALID_STATUSES = {"open", "confirmed", "rejected", "needs-info"}`):
  - Unresolved blocking drift / stale / orphan -> `"open"`
  - Unresolved `boundary_blind_spot` -> `"needs-info"`
  - Active `accepted` / `external` / `assigned_boundary` decision -> `"confirmed"`
  - Active `ignored_optional` decision -> `"rejected"`

| Condition | Exit | `exit_status` | `FactEnvelope` (`--json` stdout) |
|---|---|---|---|
| `check` proven clean (all aligned, or all blocking items have active non-stale decisions & zero unresolved blind spots; advisory-only items do not block); `inventory`, `packs`, `get`, `search`, valid `ingest`/`decide`/`verify-report` | `0` | `clean` | Valid `FactEnvelope` (`findings=[]` or all `confirmed`/`rejected`) |
| `check` has unresolved blocking `drift`, unresolved `boundary_blind_spot`, or `stale`/`orphan` decision; `verify-report` finds hallucinated `[type:fact_id]` | `1` | `gate_block` | Valid `FactEnvelope` (`findings[]` populated) |
| Invalid CLI usage, malformed `zhiyienv.toml`, legacy root decision file (`HD-ENV-1`), non-TTY `decide` (`HD-ENV-3`), invalid `ingest` contract, `.zhiyienv/**` leaked into scan inputs, or `schema_version` major mismatch | `2` | `usage_or_contract_error` | Valid `FactEnvelope` (`findings=[]`, error in `unchecked_scope`) |
| Coverage conservation mismatch (internal bug), unhandled I/O/permission error, or corrupted `.zhiyienv/decisions.json` (`decision_fp` mismatch) | `3` | `system_error` | Valid `FactEnvelope` (`findings=[]`, error in `unchecked_scope`) |

### Four-Layer Architecture & Import Rules
- **Layer 0** (`schema_core`, `rules_core`): stdlib only (`rules_core` -> `schema_core`). Zero `env_var` logic.
- **Layer 0.5** (`intake_receiver_core`): stdlib + Layer 0. Zero `env_var` logic.
- **Layer 1** (`env_var_rules_core`, `env_var_policy_core`, `python_reader_core`, `js_ts_reader_core`, `rust_reader_core`, `yaml_subset_core`, `dotenv_reader_core`, `docker_compose_reader_core`, `gha_reader_core`): stdlib + Layer 0 ONLY, plus 3 explicit intra-layer helper imports (`env_var_policy_core` -> `env_var_rules_core`; `docker_compose_reader_core` & `gha_reader_core` -> `yaml_subset_core`). Never imports Layer 2 or Layer 3.
- **Layer 2** (`domain_types_core`, `coverage_gate_core`, `decision_ledger_core`, `reconcile_core`, `query_verify_core`, `report_render_core`, `pipeline_core`): stdlib + Layer 0 (+ Layer 0.5 & Layer 2). **Zero Layer 1 imports**; receives `extractors` & `policies` via DI from Layer 3.
- **Layer 3** (`walk_adapter`, `store_adapter`, `decide_guard_adapter`, `cli`): thin I/O shell, plugin wiring, TTY guard, 8 CLI commands.
- **Layer 4** (`SKILL.md`, `<= 45` lines): AI operating contract.

### Concrete Seam Dry-Run (End-to-End Walkthrough)
Consider a 5-file repo slice:
1. `app/cfg.py` (function `load_cfg`): `env_map = env if env is not None else os.environ; k = env_map.get(name)` -> `python_reader_core` tracks the `IfExp` alias, sees dynamic key `name`, emits 1 static `boundary_blind_spot` (`dynamic_key`, `caller_file="app/cfg.py"`, `enclosing_qualname="load_cfg"`, `fact_id="a1b2c3d4e5f6"`).
2. `app/runner.py`: `subprocess.run(["python3", "-m", "worker"], env=dict(os.environ, WORKER_TOKEN="dev"))` -> `python_reader_core` resolves `-m worker` (`HD-ENV-2`), emits `boundary_provider` (`key="WORKER_TOKEN"`, `boundary="child_process:worker"`); `worker/main.py` reading `os.environ["WORKER_TOKEN"]` is satisfied (`aligned`), while an unrelated `app/api.py` reading `os.environ["WORKER_TOKEN"]` is NOT satisfied (`missing_declaration`, `exit 1`).
3. `.env`: `DATABASE_URL=postgres://...` and `OLD_FLAG=1`. Because `app/cfg.py` still has an unresolved `boundary_blind_spot` in `app_runtime`, `OLD_FLAG` is downgraded from blocking `unused_declaration` to **advisory (`exit 0`)** citing `a1b2c3d4e5f6`.
4. `compose.yml`: uses `&common-env` anchor -> `yaml_subset_core` emits `boundary_blind_spot` (`yaml_unsupported_construct`, `confirmed_by="unchecked"`, `status="needs-info"`).
5. `zhiyienv ingest` receives a `Zhiyiline` bundle (`residual_taint_checked=false`) with 2 records:
   - `{key:"API_KEY", op:"get", had_default:false, was_set:true, caller_scope:"app", caller_file:"app/cfg.py", caller_qualname:"load_cfg", line:12}` -> matches `a1b2c3d4e5f6`, attaches to `blind_spot.runtime_evidence[]` **without auto-clearing** `a1b2c3d4e5f6`.
   - `{key:"OPENAI_LOG", op:"get", had_default:true, was_set:false, caller_scope:"third_party_sdk", ...}` -> kept as advisory (`exit 0`) because `was_set=false` and `strict_third_party_env=false`.
6. `zhiyienv check --json` writes `.zhiyienv/catalog.json`, verifies `len(scanned)+len(excluded)+len(unsupported)+len(parse_error)+len(unreadable) == total_walked_entries`, emits a valid `FactEnvelope` (`exit 1`, `exit_status="gate_block"`), and shows `a1b2c3d4e5f6` with its attached `runtime_evidence: [API_KEY]` so the human can resolve it in one interactive `zhiyienv decide` step.

---

## 3a. Deliberately accepted (wide on purpose)

The goal is a fast, maintainable, zero-dependency static checker that fits **U1–U4**—not a whole-program compiler or full YAML 1.2 engine. Each case below was considered and accepted on purpose; every one stays visible rather than causing silent false clean:
- **Single-file AST/lexical analysis only**: Env dicts stored in variables across functions/files or passed through custom wrappers not listed in `zhiyienv.toml` `wrapper_calls` are emitted as `boundary_blind_spot` (`indirect_spawn_env` / residual taint), not solved via cross-file symbolic execution.
- **Minimal YAML subset (`yaml_subset_core`)**: We do not add `PyYAML` (preserves `dependencies = []`) or implement full YAML 1.2; unsupported constructs (`&`, `*`, `<<`, flow `{...}`/`[...]`, `|`/`>` with `${{ }}`/`export`, multi-doc `---`) emit `yaml_unsupported_construct` blind spots.
- **Lexical/structural extractors for JS/TS and Rust**: `js_ts_reader_core` and `rust_reader_core` use pure-stdlib lexical/structural scanning plus mandatory residual-taint fallback; JS/TS `required` is honestly `None` (`presence_unknown`) rather than guessing runtime TypeScript guards.
- **Exact byte-for-byte env key matching**: No case-folding or Unicode normalization (POSIX semantics). Windows case-insensitive env quirks are not folded.
- **TTY check is a speed bump (`HD-ENV-3`)**: Bypassable via `script -c`/PTY; real tamper resistance is enforced externally by `Zhiyi`'s guard hook + `CODEOWNERS` + CI.
- **No v0.3.1 auto-migration (`HD-ENV-1`)**: Legacy root `zhiyienv.decisions.json` / `.zhiyienv.json` fails closed with `exit 2`; users delete the legacy file and re-run `zhiyienv decide`.
- **Files outside `U3` bounds (`> 2 MiB` or binary)**: Recorded in `boundary_coverage.unreadable` without crashing or dropping; raising bounds is a one-line constant edit in `schema_core`/`rules_core`.
- **No runtime value/type validation**: Distinguishing `KEY=""` vs unset or validating `PORT="abc"` belongs to runtime config frameworks (Pydantic/Zod), not static boundary checking.

When an auditor flags any item on this list, the answer is *"accepted by usage (§3a)"*, not a new rule—unless it can produce a **silent false clean** inside U1–U4.

---

## 4. Units (Strict Top-Down DAG — 1 Map, 1 Continuous Process, Zero Batches)

All 19 pure cores go through full `Zhiyi` KP1 → KP4 (`CC <= 6`, `nesting <= 3`, `lines <= 25`, `<= 350` lines/file, zero I/O); the 4 Layer 3 thin adapters stay `<= 40` lines/fn, `<= 300` lines/file, zero business logic. Every dependency points strictly to a lower-numbered unit:

1. `schema_core` (`zhiyienv/core/schema_core.py` | lang: python | deps: none): Layer 0 `contract_kind`-agnostic dataclasses/validators (`BoundaryFact`, `BlindSpot` with `runtime_evidence[]`, `Coverage`, `Verdict`, `Decision`, `ContractKindPolicy`, `Extractor`, `DomainTypeEnvelope`, `FactEnvelope`), single-owner `U3` constants (`MAX_WALKED_ENTRIES`, `MAX_FILE_BYTES`, `MAX_PACK_BYTES`, `MAX_PACK_LIST_ITEMS`), `norm_snippet`, `fact_id`, `expr_hash`, `decision_fp`, and `pack <= 4096 B` check.
2. `rules_core` (`zhiyienv/core/rules_core.py` | lang: python | deps: `schema_core`): Layer 0 fail-closed `zhiyienv.toml` structural validator (`exclude_dirs`, `[contracts.<kind>]` delegated to injected policy) and universal default excluded directories (`.git`, `node_modules`, `__pycache__`, `.zhiyienv`) + unsupported-extension patterns.
3. `intake_receiver_core` (`zhiyienv/core/intake_receiver_core.py` | lang: python | deps: `schema_core`, `rules_core`): Layer 0.5 universal `contract_kind`-agnostic Data Receiver validating ingest envelopes, delegating record schema/filtering to `policies[contract_kind].filter_ingest_record`, deduplicating by scoped `fact_id`, preserving `unchecked` when `residual_taint_checked` is false, and routing into 4 Domain Type buckets.
4. `env_var_rules_core` (`zhiyienv/policies/env_var_rules_core.py` | lang: python | deps: `schema_core`): Layer 1 `default-v1` `env_var` taxonomy (`app_runtime`, `frontend_build`, `ci_workflow`, `container_build`, `third_party_service`, `child_process:<target>`, `external_process`, `os_builtin`, `test`), OS/toolchain built-ins, known infra images, dev-override rules, and `[contracts.env_var]` config validator (`wrapper_calls`, `spawn_boundaries` path/list/glob/`external=true`, `strict_test_env`, `strict_third_party_env`).
5. `env_var_policy_core` (`zhiyienv/policies/env_var_policy_core.py` | lang: python | deps: `schema_core`, `env_var_rules_core`): Layer 1 `ContractKindPolicy` for `env_var` owning 8-field `filter_ingest_record`, `HD-ENV-4` scope & `was_set`/`strict_third_party_env` rules, `runtime_evidence[]` attachment to matching static blind spots, `--mode service|cli|library`, blind-spot-safe `unused_declaration` downgrade, and `HD-ENV-2` `child_process:<target>` matching.
6. `python_reader_core` (`zhiyienv/readers/python_reader_core.py` | lang: python | deps: `schema_core`): Layer 1 Python AST extractor (`IfExp`/`BoolOp`/default-arg/walrus/chained alias fixpoint, `os.getenv`/`os.environ`/`BaseSettings`/`wrapper_calls`, subprocess `dict(os.environ, K=v)`/`{**os.environ, K: v}` with `HD-ENV-2` interpreter & `-m <pkg>` resolution, indirect spawn env -> `indirect_spawn_env` blind spot, pure `dict(os.environ)` -> `passthrough`, `enclosing_qualname`, mandatory residual taint pass).
7. `js_ts_reader_core` (`zhiyienv/readers/js_ts_reader_core.py` | lang: python | deps: `schema_core`): Layer 1 JS/TS extractor (`process.env`, `import.meta.env`, destructuring, `spawn(..., { env })` -> `boundary_providers`, honest `required=None`, mandatory residual taint pass).
8. `rust_reader_core` (`zhiyienv/readers/rust_reader_core.py` | lang: python | deps: `schema_core`): Layer 1 Rust lexical/structural extractor (`env::var`, `env::var_os`, `option_env!`, `env!`, `Command::env` -> `boundary_providers`, mandatory residual taint pass).
9. `yaml_subset_core` (`zhiyienv/readers/yaml_subset_core.py` | lang: python | deps: `schema_core`): Layer 1 pure-stdlib indentation-based YAML subset parser emitting `yaml_unsupported_construct` `boundary_blind_spot` on `&`, `*`, `<<`, flow `{...}`/`[...]`, block scalars `|`/`>` with `${{ }}`/`export`, or multi-doc `---`.
10. `dotenv_reader_core` (`zhiyienv/readers/dotenv_reader_core.py` | lang: python | deps: `schema_core`): Layer 1 quote-aware `.env*` extractor (active & commented declarations, `enclosing_qualname="dotenv:<section|root>"`).
11. `docker_compose_reader_core` (`zhiyienv/readers/docker_compose_reader_core.py` | lang: python | deps: `schema_core`, `yaml_subset_core`): Layer 1 multi-stage `Dockerfile*` (`ARG` vs `ENV`, `stage:<name_or_index>`) and `compose*.yml` (`services.<svc>`, `${VAR:-default}`, third-party infra attribution, dev overrides) extractor.
12. `gha_reader_core` (`zhiyienv/readers/gha_reader_core.py` | lang: python | deps: `schema_core`, `yaml_subset_core`): Layer 1 `.github/workflows/*.yml` extractor (`env:`, `secrets.*`, `vars.*`, `jobs.<job>.steps.<idx>` / `workflow.env`).
13. `domain_types_core` (`zhiyienv/core/domain_types_core.py` | lang: python | deps: `schema_core`): Layer 2 materializer for the 4 Domain Type envelopes (`boundary_consumers`, `boundary_providers`, `boundary_blind_spots`, `boundary_coverage`) enforcing `pack <= 4096 B` and `K <= 10` with exact `shown/total`.
14. `coverage_gate_core` (`zhiyienv/core/coverage_gate_core.py` | lang: python | deps: `schema_core`): Layer 2 closed 5-bucket coverage conservation verifier (mismatch -> `exit 3`) and `.zhiyienv/**` self-exclusion gate (leak -> `exit 2`).
15. `decision_ledger_core` (`zhiyienv/core/decision_ledger_core.py` | lang: python | deps: `schema_core`): Layer 2 `.zhiyienv/decisions.json` reconciler by stable `fact_id`, `decision_fp` integrity check (corrupt -> `exit 3`), `expr_hash` staleness check, and `orphan_fact_missing` detection in `stale_decisions`.
16. `reconcile_core` (`zhiyienv/core/reconcile_core.py` | lang: python | deps: `schema_core`, `coverage_gate_core`, `decision_ledger_core`): Layer 2 generic MECE cross-boundary reconciliation engine delegating per-kind policy to injected `policies: Mapping[str, ContractKindPolicy]`, emitting the single canonical deduplicated verdict list + `exit_code` (`3 > 2 > 1 > 0`).
17. `query_verify_core` (`zhiyienv/core/query_verify_core.py` | lang: python | deps: `schema_core`): Layer 2 two-level query (`packs`, `get`, `search`, `inventory`) with repeatable `--filter key=value` predicates (`contract_kind=`, `boundary=`, `status=`, `file=<glob>`, `key=<glob>`) and format-agnostic `[type:fact_id]` `verify-report`.
18. `report_render_core` (`zhiyienv/core/report_render_core.py` | lang: python | deps: `schema_core`): Layer 2 pure text & `FactEnvelope` JSON renderer derived exclusively from the single canonical verdict list (maps statuses to `{"open", "confirmed", "rejected", "needs-info"}`, emits valid `FactEnvelope` on `0/1/2/3`).
19. `pipeline_core` (`zhiyienv/core/pipeline_core.py` | lang: python | deps: `schema_core`, `rules_core`, `intake_receiver_core`, `domain_types_core`, `reconcile_core`, `query_verify_core`, `report_render_core`): Layer 2 pure orchestration core receiving injected `extractors` & `policies` from Layer 3 (zero I/O, zero Layer 1 imports).
20. `walk_adapter` (`zhiyienv/adapters/walk_adapter.py` | lang: python | deps: `schema_core`, `rules_core` | thin shell): Repo filesystem walker with 1-entry directory pruning, legacy root file detection (`HD-ENV-1` -> `exit 2`), symlink/binary/size safety guards, and raw file reader.
21. `store_adapter` (`zhiyienv/adapters/store_adapter.py` | lang: python | deps: `schema_core`, `rules_core` | thin shell): Atomic read/write for `.zhiyienv/catalog.json` (written by `check` & `inventory`; read-only for `packs`/`get`/`search`/`verify-report`) and `.zhiyienv/ingested/<source>.json`, read-only `.zhiyienv/decisions.json` loader, and `zhiyienv.toml` loader.
22. `decide_guard_adapter` (`zhiyienv/adapters/decide_guard_adapter.py` | lang: python | deps: `schema_core` | thin shell): Sole writer of `.zhiyienv/decisions.json` (`HD-ENV-3`), enforcing interactive TTY (`exit 2` otherwise), resolving `approver`, computing `decision_fp`, and supporting `--revoke <fact_id>`.
23. `cli` (`zhiyienv/cli.py` | lang: python | deps: all Layer 1 plugins, `pipeline_core`, `walk_adapter`, `store_adapter`, `decide_guard_adapter` | thin shell): Thin CLI entrypoint wiring Layer 1 `extractors` & `policies` into `pipeline_core` and exposing all 8 commands with valid `FactEnvelope` JSON on exit `0/1/2/3`.
24. `SKILL.md` (`SKILL.md` | `<= 45` lines | Layer 4): Short, focused AI operating contract.

### Mandatory 12-Case Golden Test Matrix (Verified in KP4 & `acceptance.json`)
1. `os.environ if ... else ...` alias + constant-table loop (Invariant 1, incl. real `Zhiyi` `_config_mgr.py:191`).
2. `dict(os.environ, K=v)`, `{**os.environ, K: v}`, `dict(os.environ)` passthrough (Invariant 4 & `HD-ENV-2`).
3. `python -m pkg` module spawn + indirect env-dict variable passed to spawn (`HD-ENV-2` -> `indirect_spawn_env`).
4. Single comprehension containing both `in` and `[]` (Invariant 2: zero duplicate verdicts).
5. `.py` file containing non-Python syntax (Invariant 2: single channel `boundary_coverage` only).
6. Inserting an identical read above a decided read (Invariant 3: stable `fact_id` + local ordinal).
7. Renaming a function with an existing decision (Orphan decision -> `stale_decisions`).
8. Legacy root `zhiyienv.decisions.json` present (`HD-ENV-1` -> `exit 2`).
9. Triggering `exit 2` and `exit 3` under `--json` (valid `FactEnvelope` on stdout).
10. Hand-crafted `ingest` bundle matching a static blind spot (`runtime_evidence[]` attached without auto-clearing; `third_party_sdk` `was_set=false` vs `was_set=true`).
11. `.env` declaration in a scope with an unresolved blind spot (`unused_declaration` downgraded to advisory `exit 0`).
12. YAML anchor `&` / alias `*`, flow mapping `{...}`, `run: |` with `${{ }}` (`yaml_unsupported_construct` blind spot).
