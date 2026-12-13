# Zhiyienv

> Zhiyi (執藝) — from Zuo Zhuan (《左傳·襄公十四年》): 「工執藝事以諫」
> "Craftspeople hold fast to their craft to keep things in check."

English | [繁體中文](https://github.com/Kai-Li-Solo-Dev/Zhiyienv/blob/main/README.zh-TW.md)

Deterministic, zero-LLM static checker for environment variables and deployment config.

Catches missing runtime secrets, default-value conflicts (`.env` / `Dockerfile` / code), and secrets leaked into public frontend bundles (`NEXT_PUBLIC_*`, `VITE_*`). Pure Python 3.11+, zero external dependencies.

## Install

```bash
pip install zhiyienv
# or run without installing:
uvx zhiyienv check .
```

## Usage

```bash
zhiyienv check .                      # text output with file:line and blind spots
zhiyienv check . --mode cli           # allow optional env vars with defaults (for CLI/libraries)
zhiyienv check . --json               # structured JSON for CI & AI agents
zhiyienv decide . app_runtime::MY_VAR --status accepted --reason "Injected by k8s"
zhiyienv clear . app_runtime::MY_VAR
```

## What It Checks

| Layer | Coverage |
|---|---|
| **Python** | `os.getenv`, `os.environ` (`get`/`pop`/`setdefault`/`[]`/`in`/aliases), Pydantic `BaseSettings`, dynamic & indirect `os.environ` lookups |
| **JS / TS** | `process.env` and `import.meta.env` (dot, bracket, destructuring, writes, dynamic/indirect refs) |
| **Rust** | `std::env::var` / `var_os`, `env!` / `option_env!`, dynamic calls |
| **Config & CI** | `.env*`, `Dockerfile*` (`ENV`/`ARG` + `RUN`), `compose*.yml` (incl. `- KEY` passthrough & third-party services), `.github/workflows/*.yml` |

Dynamic lookups, indirect references, and unsupported files (`.sh`, `.tf`, `.go`) fail closed (`exit 1`) instead of reporting a false clean.

### Not yet supported

These cases are outside what Zhiyienv understands today. None of them produces a false clean: each one shows up as `undecided` or as a finding for you to review and `decide`. Support may come later.

| Case | Example | What you see |
|---|---|---|
| Config libraries that read the whole environment | `envalid`'s `cleanEnv(process.env, { ... })` | One `indirect_js_env` blind spot at that call. Each variable it reads is listed as `undecided` and needs its own `decide`. |
| Compose `${VAR}` interpolation counted as a read of `.env` | `.env`: `DB_PASS=...`<br>`compose.yml`: `POSTGRES_PASSWORD=${DB_PASS}` | `DB_PASS` in `.env` is reported as declared with no read. |
| Python syntax newer than the interpreter running Zhiyienv | `except A, B:` (3.14) scanned under Python 3.13 | A `python_syntax_error` blind spot for that file. Results can differ between Python versions. |
| Saving and restoring the whole environment | `os.environ.copy()`, `os.environ.clear()`, `os.environ.update(saved)` in tests | An `unresolved_os.environ.*` blind spot for each call. |
| Shell, Terraform and Go files | `.sh`, `.zsh`, `.tf`, `.go` | One `unsupported_*` blind spot per file. Decide it, or exclude the file in `zhiyienv.toml`. |

Known limitation: blind-spot IDs number dynamic lookups in order within a file. Adding a new dynamic lookup above existing ones renumbers them, so their earlier decisions show as `stale` and need confirming again.

## Config (`zhiyienv.toml`)

```toml
[zhiyienv]
mode = "service" # "service" (default) | "cli" | "library"
exclude_dirs = ["tmp", "examples"]
extra_external = ["MY_HOST_VAR"]
```

## GitHub Actions

<!-- @link: pyproject.toml -->
```yaml
- uses: actions/checkout@v4
- uses: Kai-Li-Solo-Dev/Zhiyienv@v0.3.1
  with:
    path: .
    # mode: service # optional: service | cli | library
```

## Benchmarks (`v0.2.1`, single cold scan)

| Repo | Mode | Files | Time | Result |
|---|---|---:|---:|---|
| `fastapi/full-stack-fastapi-template` | `service` | 174 | 96 ms | 42 aligned, 3 `default_conflict` |
| `t3-oss/create-t3-app` | `service` | 190 | 44 ms | 19 aligned, 1 `boundary_mismatch` |
| `docker/awesome-compose` | `service` | 155 | 28 ms | 16 third-party aligned, 2 `default_conflict` |
| `expressjs/express` | `library` | 147 | 126 ms | `exit 0` (3 aligned, 0 drift) |
| `BurntSushi/ripgrep` | `cli` | 108 | 107 ms | 27 aligned, 0 drift |

## Architecture

Two-layer design across 9 pure units (see [structure_map.md](https://github.com/Kai-Li-Solo-Dev/Zhiyienv/blob/main/structure_map.md)):

- **Fixed Core (`model.py`, `rules_default.py`, `core_reconcile.py`)** — MECE verdicts, boundary mismatch & default-conflict rules, fail-closed exit code, fingerprint-validated human decisions, and baseline diffing.
- **Readers (`reader_python.py`, `reader_js_ts.py`, `reader_rust.py`, `reader_config.py`)** — zero-I/O extractors for Python AST, JS/TS, Rust, `.env`, `Dockerfile`, `compose*.yml`, and GitHub Actions.
- **Store & CLI (`store.py`, `cli.py`, `zhiyienv/__init__.py`)** — deterministic repo walker, config/ledger persistence, text/JSON reporter, and isolated PyPI package entrypoint.

## License

Apache-2.0 — see [LICENSE](https://github.com/Kai-Li-Solo-Dev/Zhiyienv/blob/main/LICENSE). Built with [Zhiyi](https://github.com/Kai-Li-Solo-Dev/Zhiyi).
