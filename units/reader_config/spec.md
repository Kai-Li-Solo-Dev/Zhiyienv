# reader_config Specification

## Goal
Pure configuration & deployment file reader for `zhiyienv` (zero I/O, zero LLM, Python stdlib `re` + `model` + `rules_default`). Parses `.env*`, `Dockerfile*`, `compose*.yml`, and `.github/workflows/*.yml`, emitting normalized `Fact`s, `Undecided`s (unknown service owners), and `partial_parse` entries (for unsupported YAML features such as anchors `&` / aliases `*` / merge keys `<<:`).

## Requirements
1. **`.env*` reader (`scan_env_file`)**:
   - Signature: `scan_env_file(rel_path: str, text: str, extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` if `rel_path` is not non-empty `str`, `not isinstance(text, str)`, or `extra_external` is not `None | list[str]`.
   - Determine `is_override = is_override_config_path(rel_path)`.
   - For each non-empty line:
     - Active line matching `^(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=(.*)$`: split inline comment via `split_inline_comment(raw_val)`, strip quotes; `default = None` if empty or contains `"${"` else value; `boundary = "os_builtin"` if `is_builtin_var(var, extra_external)` else (`"frontend_build"` if `is_frontend_var(var)` else `"app_runtime"`); emit `make_fact(var, boundary, "declare", rel_path, idx, stripped, default=default, is_override=is_override, source_rule="env_file")`.
     - Commented optional line matching `^#\s*([A-Z][A-Z0-9_]{2,})\s*=(.*)$`: same boundary & default logic; emit `make_fact(var, boundary, "declare_commented", rel_path, idx, stripped, default=default, is_override=is_override, source_rule="env_commented")`.
   - Return `{"facts": list[dict], "undecided": [], "partial_parse": []}`.

2. **`Dockerfile*` reader (`scan_dockerfile`)**:
   - Signature: `scan_dockerfile(rel_path: str, text: str, extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` on invalid types/empty `rel_path`.
   - For each line matching `^(ENV|ARG)\s+([A-Z][A-Z0-9_]*)(?:[=\s]+(.*))?$`:
     - Value stripped of quotes; `default = None` if empty or contains `"$"` else value.
     - `boundary = "os_builtin"` if `is_builtin_var(var, extra_external)` else (`"frontend_build"` if `is_frontend_var(var)` else (`"container_build"` if `kw == "ARG"` else `"app_runtime"`)).
     - Emit `make_fact(var, boundary, "declare", rel_path, idx, stripped, default=default, source_rule=f"dockerfile_{kw}")`.
   - For each subsequent `RUN` line referencing `$VAR` or `${VAR}` where `VAR` was declared by an `ARG` in the same Dockerfile:
     - Emit `make_fact(var, _dockerfile_boundary(var, "ARG", extra_external), "read", rel_path, idx, stripped, required=False, source_rule="dockerfile_RUN")`.
   - Return `{"facts": list[dict], "undecided": [], "partial_parse": []}`.

3. **`compose*.yml` reader (`scan_compose`)**:
   - Signature: `scan_compose(rel_path: str, text: str, repo_name: str, service_owners: dict | None = None, extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` if `rel_path` or `repo_name` is not non-empty `str`, `not isinstance(text, str)`, or optional args have wrong types.
   - Detect unsupported YAML features (lines containing YAML anchors `&name`, aliases `*name`, or merge keys `<<:` outside comments): if found, record `{"path": rel_path.strip(), "reason": "yaml_anchors_or_merge_keys"}` in `partial_parse`.
   - Determine `is_override = is_override_config_path(rel_path)` and `is_test_file = is_test_path(rel_path)`.
   - Parse `services:` blocks by indentation, extracting each service's `has_build: bool` and `image: str | None`.
   - Classify each service's boundary: `"test"` if `is_test_file`, else call `classify_compose_service(svc_name, has_build, image, repo_name, service_owners)`. If `undecided` is `True`, emit `make_undecided("unknown_service_owner", "app_runtime", rel_path, svc_line, f"service '{svc_name}' image: {image}", reason="unknown compose service owner")` and skip emitting `app_runtime` declares for that service.
   - Inside each classified service's `environment:` block, extract `KEY=VAL` / `KEY: VAL` declarations (`default = None` if `"${"` in val or empty else val; `is_override=is_override`; `service=svc_name`). Also extract `${VAR}` interpolations used by `third_party_service` services (via `extract_substitution_vars`) so root `.env` attribution knows which vars belong to third-party services (returned in `"third_party_consumed": list[str]`, sorted unique).
   - Return `{"facts": list[dict], "undecided": list[dict], "partial_parse": list[dict], "third_party_consumed": list[str]}`.

4. **GitHub Actions CI reader (`scan_ci`)**:
   - Signature: `scan_ci(rel_path: str, text: str, extra_external: list[str] | None = None) -> dict`.
   - Raise `ValueError` on invalid types/empty `rel_path`.
   - Extract `${{\s*(?:secrets|vars|env)\.([A-Z][A-Z0-9_]*)\s*}}`; `boundary = "os_builtin"` if `is_builtin_var(var, extra_external)` else `"ci"`; emit both `declare` and `read` (`required=False`, `source_rule="ci"`), since referencing `${{ secrets|vars|env.* }}` in a workflow (including under `with:`) consumes that variable.
   - Also parse workflow, job, and step `env:` YAML mapping blocks (`KEY: value` indented under `env:`): for each valid env var key `KEY`, emit both `declare` and `read` (`required=False`, `source_rule="ci_env"`) under `boundary = "os_builtin"` if `is_builtin_var(var, extra_external)` else `"ci"`, since CI `env:` entries are consumed by the executed step/job commands.
   - Return `{"facts": list[dict], "undecided": [], "partial_parse": []}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Depends ONLY on Python stdlib (`re`), `model`, and `rules_default` (plus internal pre-provided text/validation helpers in `import.txt`).
