# Unit Design: `gha_reader_core`

- **Module**: `zhiyienv/readers/gha_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`, `yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Scope Hierarchy & Launch Edges (`SPEC-GHA-01`)
1. Parses via `yaml_subset_core.parse_yaml_subset(content, file_path, scope_id=f"gha:{file_path}#workflow")`, propagating `blind_spots`.
2. Hierarchy (`inherits_env=True`): `gha:{file_path}#workflow` -> `gha:{file_path}#job.{job}` -> `gha:{file_path}#job.{job}.step.{idx}`.
3. `env:` at workflow/job/step -> `make_provider(..., kind="gha_env", norm_snippet=normalize_snippet(f"{k}: {v}"))`.
4. `${{ secrets.K }}` / `${{ vars.K }}` -> `make_consumer(..., kind="gha_secret" | "gha_var")`.
5. `uses:` -> `make_launch_edge(..., target_kind="external_binary", target_ref=uses_val.strip(), norm_snippet=f"uses: {uses_val.strip()}")`.
6. Bounded `run:` leading-command extraction:
   - `pytest`/`unittest`/`python[3] -m pytest|unittest` -> `("repo_target", "repo:root")`.
   - `python[3] -m <pkg>` -> `("repo_target", f"{pkg.replace('.', '/')}.py")`; `python[3] <script>` -> `("repo_target", script)`.
   - `cargo build|test|run|check` -> `[("repo_target", "cargo_build"), ("external_binary", "cargo")]`.
   - Known external binaries (`gh`, `git`, `curl`, `docker`, `pip`, `pip3`, `npm`, `npx`, `node`, `zhiyi`, `bwrap`, `uv`, `ruff`, `mypy`, `make`, `go`, `rustc`, `jq`, `aws`, `gcloud`, `kubectl`, `helm`, `terraform`) -> `("external_binary", cmd)`.
   - Step with `env:` and dynamic (`$var`/`eval`/`exec`/`bash -c`/`sh -c`) or unrecognized `run:` -> `make_blind_spot(rule_id="dynamic_launch_target", scope_id=step_scope, detail="Unrecognized or dynamic run command with env:", ...)`.
