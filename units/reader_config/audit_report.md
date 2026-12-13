[PASS] kp-audit reader_config (12.8s)

# Cold Audit: reader_config

## 0. Spec Self-Contradictions & Precision Traps

**No internal contradictions found in spec.md.** The requirements are consistent and well-defined.

**Precision trap check:** The spec uses `ceil(pct / 100 * n)`-style formulas? No. All regex patterns and boundary rules are deterministic. No float arithmetic is involved.

**Boundary rules check:** All boundary assignments are explicit (os_builtin → frontend_build → app_runtime/container_build/ci/test/third_party_service). No undefined tie-breaking.

**No `## 0. Usage` section in structure_map.md for this unit** — not applicable.

**Verdict: No contradictions found.**

---

## 1. Field / Naming / Spec Drift

**design.md vs spec.md alignment:**
- `scan_env_file`: design.md implements all spec.md requirements (active lines, commented lines, export prefix, inline comments, boundary logic, validation). ✅
- `scan_dockerfile`: design.md implements all spec.md requirements (ENV/ARG parsing, RUN reads, boundary logic, validation). ✅
- `scan_compose`: design.md implements all spec.md requirements (YAML unsupported detection, service parsing, boundary classification, third_party_consumed). ✅
- `scan_ci`: design.md implements all spec.md requirements (secrets/vars/env patterns, env: blocks, boundary logic, validation). ✅

**Minor drift:** spec.md REQ-3 says `scan_compose` returns `"third_party_consumed": list[str]` (sorted unique). design.md implements `sorted(set(third_party))` — consistent. ✅

**No naming drift found.**

---

## 2. Redundancy or Over-Engineering

**No significant redundancy.** Each helper function serves a distinct purpose:
- `_validate_reader_args` — shared validation (not redundant)
- `_strip_quotes` — used by both `_env_value` and `scan_dockerfile` (not redundant)
- `_env_value` — used by `scan_env_file` and `_compose_service_facts` (not redundant)
- `_env_boundary` — used by `scan_env_file` only (could inline, but acceptable for clarity)
- `_dockerfile_boundary` — used by `scan_dockerfile` only (acceptable)
- `_has_yaml_unsupported` — used by `scan_compose` only (acceptable)
- `_parse_env_line` — used by `_compose_service_facts` only (acceptable)
- `_parse_compose_services`, `_compose_step`, `_start_service`, `_service_field`, `_compose_service_facts` — all necessary for compose parsing decomposition

**No over-engineering detected.**

---

## 3. Business Logic / Mutual-Exclusion Bugs

### Loop termination / cross-function reuse:
- `_compose_step` uses `any()` conditions correctly for state transitions. ✅
- `_parse_compose_services` iterates all lines, skipping blanks/comments. ✅
- `_dockerfile_run_reads` (external helper) is called after main ENV/ARG loop — no interference. ✅

### Rounding rules:
- No rounding rules in this unit. ✅

### Potential bug: `_env_value` in `scan_dockerfile`
- spec.md REQ-2 says: `default = None if empty or contains "$" else value`
- design.md `scan_dockerfile` uses: `default = None if any((not val, "$" in val)) else val`
- This is **correct** — it checks for `$` not `${` (Dockerfile uses `$VAR` syntax). ✅

### Potential bug: `_env_value` in `_compose_service_facts`
- `_compose_service_facts` calls `_env_value(val_str)` where `val_str = str(val)` and `val` comes from `_parse_env_line`.
- `_env_value` checks for `"${" in val` — but compose files can use `$VAR` (without braces) too.
- **This is a spec gap:** spec.md REQ-3 says `default = None if "${" in val or empty else val` — but compose files support `$VAR` syntax. The design.md follows spec.md exactly, so this is a **spec limitation**, not a design bug. Flagged for awareness but not a design error.

### Mutual exclusion: `_compose_service_facts` returns early for undecided services
- When `cls["undecided"]` is True, the function appends to `undecided` list and returns — **no facts are emitted for that service**. ✅

---

## 4. Missing Critical Edge-Case Tests

### Validation tests:
| Validation | Tested? | Test file |
|---|---|---|
| `_validate_reader_args` empty rel_path | ✅ | `cases__validate_reader_args.json` |
| `_validate_reader_args` non-str rel_path | ✅ | same |
| `_validate_reader_args` None rel_path | ✅ | same |
| `_validate_reader_args` non-str text | ✅ | same |
| `_validate_reader_args` extra_external wrong type | ✅ | same |
| `_validate_reader_args` extra_external list with non-str | ✅ | same |
| `scan_env_file` empty rel_path | ✅ | `cases_scan_env_file.json` |
| `scan_env_file` non-str text | ✅ | same |
| `scan_env_file` bad extra_external | ✅ | same |
| `scan_dockerfile` empty rel_path | ✅ | `cases_scan_dockerfile.json` |
| `scan_dockerfile` non-str text | ✅ | same |
| `scan_dockerfile` bad extra_external | ✅ | same |
| `scan_compose` empty rel_path | ✅ | `cases_scan_compose.json` |
| `scan_compose` empty repo_name | ✅ | same |
| `scan_compose` non-str text | ✅ | same |
| `scan_compose` bad service_owners | ✅ | same |
| `scan_compose` bad extra_external | ✅ | same |
| `scan_ci` empty rel_path | ✅ | `cases_scan_ci.json` |
| `scan_ci` non-str text | ✅ | same |
| `scan_ci` bad extra_external | ✅ | same |

### Boundary tests:
| Boundary | Tested? | Test file |
|---|---|---|
| `_env_boundary` os_builtin | ✅ | `cases__env_boundary.json` |
| `_env_boundary` frontend_build | ✅ | same |
| `_env_boundary` app_runtime | ✅ | same |
| `_env_boundary` extra_external | ✅ | same |
| `_env_boundary` empty var | ✅ | same |
| `_dockerfile_boundary` os_builtin ENV | ✅ | `cases__dockerfile_boundary.json` |
| `_dockerfile_boundary` frontend_build ENV | ✅ | same |
| `_dockerfile_boundary` container_build ARG | ✅ | same |
| `_dockerfile_boundary` app_runtime ENV | ✅ | same |
| `_dockerfile_boundary` extra_external | ✅ | same |
| `_dockerfile_boundary` empty var | ✅ | same |
| `_dockerfile_boundary` other keyword | ✅ | same |

### Edge-case tests:
| Edge case | Tested? | Test file |
|---|---|---|
| `_env_value` plain value | ✅ | `cases__env_value.json` |
| `_env_value` inline comment | ✅ | same |
| `_env_value` quoted value | ✅ | same |
| `_env_value` substitution returns None | ✅ | same |
| `_env_value` empty string | ✅ | same |
| `_env_value` whitespace only | ✅ | same |
| `_env_value` comment only | ✅ | same |
| `_env_value` partial substitution | ✅ | same |
| `_strip_quotes` double/single/no/mismatched | ✅ | `cases__strip_quotes.json` |
| `_has_yaml_unsupported` anchor/alias/merge | ✅ | `cases__has_yaml_unsupported.json` |
| `_has_yaml_unsupported` comment with anchor | ✅ | same |
| `_has_yaml_unsupported` anchor in string value | ✅ | same |
| `_parse_env_line` dash/colon/no-separator | ✅ | `cases__parse_env_line.json` |
| `_parse_env_line` empty/multiple separators | ✅ | same |
| `_parse_env_line` whitespace | ✅ | same |
| `_parse_env_line` invalid var name | ✅ | same |
| `scan_env_file` commented requires 3-char name | ✅ | `cases_scan_env_file.json` |
| `scan_env_file` blank/lowercase ignored | ✅ | same |
| `scan_env_file` export prefix | ✅ | same |
| `scan_env_file` interpolation default None | ✅ | same |
| `scan_dockerfile` space-separated form | ✅ | `cases_scan_dockerfile.json` |
| `scan_dockerfile` quoted value stripped | ✅ | same |
| `scan_dockerfile` no value default None | ✅ | same |
| `scan_dockerfile` non-matching lines ignored | ✅ | same |
| `scan_dockerfile` ARG consumed in RUN | ✅ | same |
| `scan_compose` YAML unsupported merge key | ✅ | `cases_scan_compose.json` |
| `scan_compose` test path boundary | ✅ | same |
| `scan_compose` colon syntax | ✅ | same |
| `scan_compose` default None for substitution | ✅ | same |
| `scan_compose` invalid env name filtered | ✅ | same |
| `scan_compose` is_override true | ✅ | same |
| `scan_compose` third_party with substitution | ✅ | same |
| `scan_compose` multiple services mixed | ✅ | same |
| `scan_compose` empty text | ✅ | same |
| `scan_compose` comment lines ignored | ✅ | same |
| `scan_ci` basic secrets | ✅ | `cases_scan_ci.json` |
| `scan_ci` os_builtin boundary | ✅ | same |
| `scan_ci` vars and env contexts | ✅ | same |
| `scan_ci` multiple matches same line | ✅ | same |
| `scan_ci` empty text | ✅ | same |
| `scan_ci` extra_external makes os_builtin | ✅ | same |
| `scan_ci` non-matching pattern ignored | ✅ | same |
| `scan_ci` CI job env block | ✅ | same |

### Missing tests:
- **`_compose_service_facts`**: No test for `service_owners` dict being passed (only None tested). The `classify_compose_service` call with `service_owners` is not directly tested.
- **`scan_compose`**: No test for `service_owners` dict being passed (only None tested). The `third_party_service_with_substitution_vars` test uses `{"db": "third_party"}` but this is a service_owners dict — however, the test expects `boundary: "third_party_service"` which requires `classify_compose_service` to return that boundary. This is an integration test that depends on `rules_default.classify_compose_service` behavior.
- **`scan_ci`**: No test for `env:` block with multiple entries or nested structure (e.g., step-level env vs job-level env).

**These are minor gaps — not critical for correctness but worth noting.**

---

## 5. Requirement-by-Requirement Audit

**REQ-1: `.env*` reader (`scan_env_file`): PASS**
- `scan_env_file` implemented with all required features: active lines, commented lines (3+ char names), export prefix, inline comment splitting, quote stripping, boundary logic, validation. ✅
- Tested in `cases_scan_env_file.json` (13 cases) and `cases__env_value.json` (12 cases), `cases__env_boundary.json` (8 cases), `cases__strip_quotes.json` (9 cases), `cases__validate_reader_args.json` (8 cases). ✅

**REQ-2: `Dockerfile*` reader (`scan_dockerfile`): PASS**
- `scan_dockerfile` implemented with all required features: ENV/ARG parsing, space-separated form, quote stripping, `$` detection for default=None, boundary logic, RUN reads for ARG vars, validation. ✅
- Tested in `cases_scan_dockerfile.json` (13 cases) and `cases__dockerfile_boundary.json` (12 cases). ✅

**REQ-3: `compose*.yml` reader (`scan_compose`): PASS**
- `scan_compose` implemented with all required features: YAML unsupported detection, service parsing, boundary classification, environment block parsing (KEY=VAL and KEY: VAL), third_party_consumed extraction, is_override/is_test, validation. ✅
- Tested in `cases_scan_compose.json` (18 cases) and all compose helper test files. ✅

**REQ-4: GitHub Actions CI reader (`scan_ci`): PASS**
- `scan_ci` implemented with all required features: `${{ secrets|vars|env.VAR }}` pattern, `env:` YAML blocks, both declare+read emission, boundary logic, validation. ✅
- Tested in `cases_scan_ci.json` (11 cases). ✅

**No FLAG items found.**

---

## VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/reader_config`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
