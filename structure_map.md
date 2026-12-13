# zhiyienv Structure Map

> **One-line positioning**: Boundary-aware static environment-variable & deployment-config checker — a fixed core that never reports a false clean, surrounded by swappable readers and rule sets.

## 0. Usage

- **Who:**
  1. **Human:** a solo developer, small team (1–10), or open-source maintainer who owns both application code and deployment/config files (`.env.example`, `Dockerfile`, `compose.yml`, CI workflows).
  2. **AI:** a coding agent modifying the repository that needs a deterministic ground-truth check before handing work back.
- **When / why:** after editing code or config, before committing, opening a PR, or deploying (locally or in CI), to learn which env vars are provably aligned, which are mismatched, and what the tool could not check — without starting the app or touching production secrets.
- **With what:** `zhiyienv check|inventory|scan|decide|clear <repo> [--json]`. Pure Python stdlib (Python ≥ 3.11), zero runtime dependencies, zero LLM. Outputs concise human text, structured JSON for AI/scripts, and a CI exit code.
- **Scale / bounds:** repos of 10–2,000 files, any project layout or stack. Python, JS/TS, Rust, `.env*`, `Dockerfile*`, `compose*.yml`, and `.github/workflows/*.yml` readers in v1; more readers added as swappable modules.
- **What they value (ranked):**
  1. **Never told "clean" when it is not:** anything static rules cannot prove — including unseen file types or unparsed syntax — is reported as `undecided`, never defaulted to `clean`.
  2. **Every finding is verifiable:** `file:line`, verbatim snippet, boundary, fingerprint, and the rule that produced it.
  3. **Explicit blind spots:** coverage always reports scanned files, excluded files, unsupported files (no reader), partial parses, and unreadable files.
  4. **Human decisions are recorded, not overwritten:** policy choices (e.g. optional knobs, accepted `undecided` items) live in a decision ledger that keeps CI green without altering the underlying facts, and auto-invalidates when the referenced code/config changes.
  5. **Fast, deterministic, zero setup:** millisecond scans, same input produces same output.
- **Out of scope:**
  - Reading or validating real production secret values against live services.
  - Running containers or executing user code.
  - Replacing typed config frameworks (Pydantic, Zod, etc.).
  - Any LLM call.
  - Deciding team policy on behalf of the human.

## 1. Reference Structure

Primary reference studied directly from source: **`dotenv-linter`** (`/tmp/env-proto-repos/dotenv-linter`, Rust 5-crate workspace).

| Layer | Reference implementation (files & functions read) | What it gives | Trade-off / where it breaks for `zhiyienv` |
|---|---|---|---|
| **Core data contract** | `dotenv-core/src/lib.rs`: `LineEntry`, `split_inline_comment()`, `closing_brace()`, `substitution_key_name()`, `get_substitution_keys()` | Pure zero-I/O data model; quote-aware inline comment splitting and nested `${BAR:-${BAZ}}` extraction. | Single-file line model for `.env` only; cannot represent code AST reads, boundaries, blind spots, or human decisions. |
| **File discovery** | `dotenv-finder/src/lib.rs`: `FinderBuilder`, `Finder::find()`, `find_dotenv_paths()` | Clean separation between path traversal/canonicalized exclusions and content parsing (`dotenv_finder::parse`). | Only discovers `.env*` files; silently ignores unreadable directories (`read_dir().ok()`) and unseen file types. |
| **Pure check engine** | `dotenv-analyzer/src/lib.rs`: `check()`, `fix()`, `Warning`, `LintKind`, `Settings` | Pure zero-I/O check functions; easy unit testing (`check_test` helper). | Closed-world syntax checks on one `.env` file at a time; no `undecided` state or uncertainty propagation. |
| **Cross-file diff & CLI** | `dotenv-cli/src/lib.rs`: `diff()`, `check_files()`; `dotenv-cli/src/diff.rs`: `ExcludeFile`, `ExcludeKey`, `DiffWarning`; `output/{check,diff,fix}.rs` | Clean CLI shell separated from rendering; path-scoped key exclusions (`ExcludeKey`). | `diff()` dumps all files into one flat `HashSet` (no boundaries), silently returns `0` when `< 2` `.env` files exist, and has no decision ledger or baseline awareness. |

**What we adopt:** 4-layer separation (zero-I/O contract → isolated file walker → pure check engine → thin CLI/renderer), quote-aware `.env` / `${VAR:-default}` parsing, and path-scoped exclusions.
**What we omit:** auto-`fix` file rewriting, single-file style lints (key ordering, blank lines).

## 2. Current Structure

- Fresh product scaffold initialized via `harness init-product`; no product modules implemented yet.
- Validated via three throwaway discovery prototypes (`env_proto.py` v1 flat set-diff; `env_proto_v2.py` v2 boundary-aware; `env_proto_v3.py` v3 with `BaseSettings` AST, Compose self-image, honest JS/TS `presence_unknown`) across 5 unmodified real repos:
  - `full-stack-fastapi-template` (174 files, 90.0 ms): v1 reported 25 false unused; v2 dropped `unused` to 0 (`shadowed=19`); v3 extracted Pydantic `BaseSettings` fields (`aligned=12`, `miss_req=0`, `undecided=0`) and surfaced 4 project-level classification rules: (a) root `.env` vars consumed by third-party Compose services (`POSTGRES_PASSWORD`), (b) `compose.override.yml` / `*.dev.yml` local dev overrides (`SMTP_PORT=1025`), (c) Compose test services (`playwright`), and (d) Dockerfile toolchain prefixes (`UV_`, `PIP_`).
  - `umami` (1,561 files, 649.8 ms): v3 classified self-image (`umami-software/umami`) as `app_runtime` (`aligned=6`) and eliminated all 35 false `miss_req` via honest `required=None` (`presence_unknown`), with `unused=0`.
  - `httpx` (62 files, 157.1 ms): v3 reported **0** false positives.
  - `ripgrep` (108 files, 142.3 ms): v3 dropped `unused` from 7 to **0**, isolating the 2 real optional CLI vars (`RIPGREP_CONFIG_PATH`, `RIPGREP_THREADS`).
  - `~/harness` (760 files, 1.59 s): AST `Load` vs `Store` classified `os.environ["CUDA_VISIBLE_DEVICES"] = ""` as a write; pinpointed exact `os.environ[...]` required lines (`DSH`, `TYPESAFE_API_KEY`); detected 5 dynamic reads (`f"ZHIYI_{slot}_API_KEY"`) as `undecided`.

## 3. Target Structure

### Fixed Core Layer (modules cannot weaken it)

The core answers one question and nothing else:

> **For every environment variable discovered in this repository, is it provably aligned within its boundary, and if not, what exact facts, blind spots, and human decisions are known about it?**

1. **Total verdicts (closed set):** every `(boundary, var)` gets exactly one verdict from: `aligned` · `missing_declaration` · `unused_declaration` · `default_conflict` · `boundary_mismatch` · `undecided`.
2. **Clean is proven, never defaulted:** `aligned` only when both read and declaration exist in the same boundary, no literal default conflicts, and no unresolved blind spot (dynamic reader, partial parse, or unsupported file type affecting that scope) undermines the conclusion. Anything unrecognized is `undecided`.
3. **Evidence on every non-aligned verdict:** `file:line`, verbatim snippet, boundary, content fingerprint (`norm_fingerprint`), and the deciding `rule_id`.
4. **Unseen & unreadable are first-class blind spots (`Coverage`):** files scanned, files excluded (with rule), files **unsupported** (potential code/config/infra files with no reader, e.g. `.sh`, K8s manifests, `.go`, Terraform), files with **partial_parse** (syntax outside a reader's supported subset, e.g. YAML anchors), and files unreadable. The core never treats unseen files as non-existent; unresolved blind spots downgrade affected conclusions to `undecided`.
5. **Human decisions are recorded separately from facts (`Decision`):** the core defines a decision ledger (`finding_id`, `fingerprint`, `status`: `accepted` | `external` | `ignored_optional` | `assigned_boundary`, `reason`). A matching active decision silences CI failure for that finding **without altering the underlying fact**. If the underlying code or config changes (fingerprint mismatch), the decision automatically becomes `stale` and the finding resurfaces.
6. **Rule provenance & determinism:** outputs and baselines record which modules and rule-set versions produced them. `zhiyienv`'s own outputs (`.zhiyienv.json`, `zhiyienv.decisions.json`) are never scan inputs.

### Swappable Modules Around the Core (enabled by rule set)

| Module | Decides | Rule sets (examples) | May NOT |
|---|---|---|---|
| **Scope** (`store`) | which files are scanned, excluded, or flagged as `unsupported` | default excludes, unsupported infra/code globs (`.sh`, `k8s/**`, `*.tf`, `*.go`) | drop files silently: every skipped or unsupported file appears in `Coverage` |
| **Readers** (`reader_python`, `reader_js_ts`, `reader_rust`, `reader_config`) | how a file becomes `Fact`s and `Undecided`s (`dynamic`, `partial_parse`) | Python AST + `BaseSettings`, JS/TS, Rust, `.env*`, `Dockerfile*`, `compose*.yml`, GitHub Actions | assign verdicts or suppress blind spots |
| **Classifiers** (`rules_default`) | boundary names, OS/toolchain built-ins (`UV_`, `PIP_`), frontend prefixes (`VITE_`), known infra images (`postgres`), test service names, override filenames (`*.override.yml`) | `default-v1` + user overrides in `zhiyienv.toml` | hardcode project-specific rules inside `model` or `core_reconcile` |
| **Baseline Diff** (in `core_reconcile`) | added / removed / changed env vars since last `scan` | optional for repos without `.env.example` | override current-state `undecided` blind spots |

### Layering & Dependency DAG
- **Core Contract (`model`, zero I/O, deps: none):** `Fact`, `Undecided`, `Verdict`, `Decision`, `Coverage`, `Provenance` constructors/validators, `is_valid_env_name`, `norm_fingerprint`, quote-aware `.env` / `${VAR}` helpers. `boundary` is an open non-empty `str` (no hardcoded boundary enum or built-in lists).
- **Core Engine (`core_reconcile`, zero I/O, deps: `model` only):** boundary-scoped MECE verdict assignment, blind-spot degradation (`shadowed_by_undecided`, `unsupported_scope_blind_spot`), human decision overlay with fingerprint staleness check, and baseline inventory diff.
- **Swappable Default Rule Set (`rules_default`, zero I/O, deps: `model`):** versioned `default-v1` boundary taxonomy, built-in/toolchain/frontend classifiers, infra image table, test service / dev-override rules, and unsupported-file detectors.
- **Moveable Readers (`reader_python`, `reader_js_ts`, `reader_rust`, `reader_config`, zero I/O, deps: `model`, `rules_default`):** pure parsers emitting `Fact` + `Undecided`.
- **Thin I/O Shell (`store`, `cli`):** repo walker + `Coverage` tracker, `zhiyienv.toml` / `zhiyienv.decisions.json` / `.zhiyienv.json` persistence, and `check` / `inventory` / `scan` / `decide` / `clear` CLI commands with concise human text, structured AI JSON, and decision-aware CI exit codes (`0` = proven clean or all non-aligned findings have active human decisions; `1` = unresolved findings; `2` = runtime/config error).

### Seam Dry-Run (`full-stack-fastapi-template` slice + unseen `.sh` + human decision)
- **Input files:**
  - `backend/app/core/config.py`: `class Settings(BaseSettings): DATABASE_URL: str; SECRET_KEY: str = "changeme"`
  - `frontend/src/client.ts`: `const base = import.meta.env.VITE_API_URL`
  - `compose.yml`: `backend` (`build: ./backend`, `DATABASE_URL`) + `db` (`image: postgres:16`, `${POSTGRES_PASSWORD}`)
  - `.env`: `DATABASE_URL=...`, `VITE_API_URL=...`, `POSTGRES_PASSWORD=...`, `LEGACY_FLAG=1`
  - `scripts/prestart.sh`: unsupported shell script (no shell reader in v1)
  - `zhiyienv.decisions.json`: human recorded `ignored_optional` for `SECRET_KEY` with matching fingerprint.
- **Handoff:**
  1. `store.walk_repo` → files to readers + `Coverage(scanned=4, unsupported=[{"path": "scripts/prestart.sh", "rule": "unsupported_shell"}], excluded=..., unreadable=[])`.
  2. `reader_python` (using `rules_default`) → `Fact(DATABASE_URL, "app_runtime", "read", required=True)`, `Fact(SECRET_KEY, "app_runtime", "read", required=False, default="changeme")`.
  3. `reader_js_ts` → `Fact(VITE_API_URL, "frontend_build", "read", required=None)`.
  4. `reader_config` → `Fact(DATABASE_URL, "app_runtime", "declare")`, `Fact(LEGACY_FLAG, "app_runtime", "declare")`, `Fact(VITE_API_URL, "frontend_build", "declare")`, `Fact(POSTGRES_PASSWORD, "third_party_service", "declare")` (attributed to `third_party_service` because consumed by `db`).
  5. `core_reconcile.reconcile` →
     - `frontend_build`: `VITE_API_URL` → `aligned`
     - `app_runtime`: `DATABASE_URL` → `aligned`; `SECRET_KEY` → `missing_declaration (optional)` with `decision: ignored_optional (active)` (does not fail CI); `LEGACY_FLAG` → `undecided` (downgraded from `unused_declaration` because `scripts/prestart.sh` is an unresolved `unsupported` blind spot in the repo!).
  6. `cli` → prints exact finding + blind spot (`scripts/prestart.sh`) + active decision count; exit code `1` until `LEGACY_FLAG` is removed or `scripts/prestart.sh` is decided/excluded.

## 4. Units
1. model (lang: python | deps: none): Pure fixed-core data contracts (Fact, Undecided, Verdict, Decision, Coverage, Provenance), env-name validation, norm_fingerprint, and quote-aware .env and ${VAR} helpers (zero I/O, no hardcoded project rules)
2. rules_default (lang: python | deps: model): Swappable default-v1 classification rule set (7 default boundaries, OS/toolchain/frontend classifiers, known infra images, test service and dev-override rules, unsupported-file patterns) (zero I/O)
3. reader_python (lang: python | deps: model, rules_default): Pure Python AST reader for os.getenv/os.environ Load vs Store, Pydantic BaseSettings fields and env_prefix, and dynamic/syntax Undecided detection (zero I/O)
4. reader_js_ts (lang: python | deps: model, rules_default): Pure JS/TS reader for process.env, import.meta.env, destructuring, write detection, honest required/optional/unknown classification, and dynamic Undecided detection (zero I/O)
5. reader_rust (lang: python | deps: model, rules_default): Pure Rust reader for env::var, env::var_os, option_env!, env!, and dynamic Undecided detection (zero I/O)
6. reader_config (lang: python | deps: model, rules_default): Pure config reader for .env* (active and commented), Dockerfile* (ARG vs ENV), compose*.yml (per-service boundary and YAML partial_parse), and GitHub Actions workflows (zero I/O)
7. core_reconcile (lang: python | deps: model): Pure fixed-core reconciliation engine enforcing MECE verdicts, proven-clean rule, blind-spot degradation, human Decision overlay with fingerprint staleness, and baseline inventory diff (zero I/O)
8. store (lang: python | deps: model, rules_default): Repository walker with explicit Coverage (scanned, excluded, unsupported, unreadable), zhiyienv.toml config loader, zhiyienv.decisions.json ledger, and .zhiyienv.json baseline store
9. cli (lang: python | deps: model, rules_default, reader_python, reader_js_ts, reader_rust, reader_config, core_reconcile, store): Thin CLI shell implementing zhiyienv check, inventory, scan, decide, and clear with human text, AI JSON, and decision-aware exit codes
