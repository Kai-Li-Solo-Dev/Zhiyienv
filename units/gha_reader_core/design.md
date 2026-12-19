# Design: `gha_reader_core`

- **Module Path**: `zhiyienv/readers/gha_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `re`, `zhiyienv.core.schema_core`, `zhiyienv.readers.yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Overview

`gha_reader_core` extracts GitHub Actions workflow environment providers (`env:`) and secret/variable consumers (`${{ secrets.KEY }}`, `${{ vars.KEY }}`) from workflow YAML text, while preserving all `yaml_subset_core` blind spots (such as `run: |` block scalars containing `${{ }}` or `export `, flow sequences/mappings, anchors/aliases, or indentation errors).

## Public API

### `extract_gha_workflow(file_path: str, content: str) -> dict`
1. Validate inputs via `_validate_workflow_inputs(file_path, content)`:
   - `file_path` must be a non-empty `str`; otherwise raise `ValueError`.
   - `content` must be an instance of `str`; otherwise raise `ValueError`.
2. Parse `content` via:
   ```python
   parsed = yaml_subset_core.parse_yaml_subset(
       content, file_path, contract_kind="env_var", boundary="ci_workflow"
   )
   ```
3. Extract `providers` via `_collect_env_providers(parsed["data"], parsed["line_map"], file_path)`:
   - Workflow-level `data["env"]` (if `dict`): `enclosing_qualname = "workflow.env"`, YAML path prefix `"env"`.
   - For each `job_name, job_obj` in `data["jobs"]` (if `dict`):
     - Job-level `job_obj["env"]` (if `dict`): `enclosing_qualname = f"jobs.{job_name}.env"`, YAML path prefix `f"jobs.{job_name}.env"`.
     - For each `idx, step` in `enumerate(job_obj["steps"])` (if `list` and `step` is `dict`):
       - Step-level `step["env"]` (if `dict`): `enclosing_qualname = f"jobs.{job_name}.steps.{idx}"`, YAML path prefix `f"jobs.{job_name}.steps.{idx}.env"`.
   - Each entry in an `env:` dict with a non-empty `str` key produces a `boundary_providers` fact via `schema_core.make_boundary_fact(...)`:
     - `domain_type="boundary_providers"`
     - `contract_kind="env_var"`
     - `key=key`
     - `boundary="ci_workflow"`
     - `kind="gha_env"`
     - `file_path=file_path`
     - `enclosing_qualname=enclosing_qualname`
     - `line=line_map.get(f"{yaml_prefix}.{key}", line_map.get(yaml_prefix, 0))`
     - `norm_snippet=schema_core.normalize_snippet(f"{key}: {'' if val is None else val}")`
4. Extract `consumers` via `_collect_expr_consumers(parsed["data"], parsed["line_map"], file_path)`:
   - Recursively walks `dict` and `list` nodes in `parsed["data"]`, tracking the dot-separated YAML `path` (e.g. `"jobs.build.steps.0.env.API_TOKEN"`).
   - On every `str` node, scans with `_GHA_EXPR_RE = re.compile(r"\$\{\{\s*(secrets|vars)\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")`.
   - Maps `"secrets"` -> `kind="gha_secret"` and `"vars"` -> `kind="gha_var"`.
   - Tracks `(enclosing_qualname, kind, key)` counts in `seen` to assign deterministic `ordinal` values (`0` for first occurrence, `1+` for repeats in the same string).
   - Produces a `boundary_consumers` fact via `schema_core.make_boundary_fact(...)`:
     - `domain_type="boundary_consumers"`
     - `contract_kind="env_var"`
     - `key=key`
     - `boundary="ci_workflow"`
     - `kind=kind`
     - `file_path=file_path`
     - `enclosing_qualname=path or "workflow"`
     - `line=line_map.get(path, 0)`
     - `norm_snippet=schema_core.normalize_snippet(text)`
     - `ordinal=ordinal`
5. Preserve ALL `blind_spots` from `parsed["blind_spots"]` without filtering or mutation.
6. Return `{"consumers": consumers, "providers": providers, "blind_spots": list(parsed["blind_spots"])}`.

## Helper Decomposition

- `_validate_workflow_inputs(file_path: str, content: str) -> None`
- `_extract_env_block(env_map: object, file_path: str, enclosing_qualname: str, yaml_prefix: str, line_map: dict, out: list[dict]) -> None`
- `_collect_step_env_providers(job_name: str, job_obj: dict, line_map: dict, file_path: str, out: list[dict]) -> None`
- `_collect_env_providers(data: object, line_map: dict, file_path: str) -> list[dict]`
- `_scan_str_expressions(text: str, path: str, line_map: dict, file_path: str, seen: dict, out: list[dict]) -> None`
- `_collect_expr_consumers(node: object, line_map: dict, file_path: str, path: str = "", seen: dict | None = None, out: list[dict] | None = None) -> list[dict]`
