# Unit Spec: `gha_reader_core`

- **Module Path**: `zhiyienv/readers/gha_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`, `yaml_subset_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-GHA-01 (GitHub Actions Workflow Extractor)**:
  - `extract_gha_workflow(file_path: str, content: str) -> dict`:
    - Validate non-empty `file_path` and `isinstance(content, str)` (raise `ValueError` otherwise).
    - Parse via `yaml_subset_core.parse_yaml_subset(content, file_path, contract_kind="env_var", boundary="ci_workflow")` and preserve ALL returned `blind_spots` (including `run: |` with `${{ }}`).
    - Extract workflow-level `env:` (`enclosing_qualname="workflow.env"`) and job/step-level `env:` (`enclosing_qualname=f"jobs.{job}.steps.{idx}"` or `f"jobs.{job}.env"`) as `boundary_providers` (`boundary="ci_workflow"`, `kind="gha_env"`).
    - Extract `${{ secrets.KEY }}` and `${{ vars.KEY }}` references in string values as `boundary_consumers` (`boundary="ci_workflow"`, `kind="gha_secret"` / `"gha_var"`).
    - Return `{"consumers": consumers, "providers": providers, "blind_spots": blind_spots}`.
