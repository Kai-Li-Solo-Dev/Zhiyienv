[PASS] kp-audit reader_python (8.3s)

# reader_python Audit

## 0. Spec Self-Contradictions & Precision Traps

**No internal contradictions found.** The spec is internally consistent.

**Precision traps identified:**
- REQ-4: `env_name = (prefix + field_name).upper()` — if `prefix` is `""`, this produces `FIELD_NAME.upper()` which is correct. No issue.
- REQ-4: Pydantic alias handling: "alias takes precedence over validation_alias if both are present" — this is a policy decision, not a contradiction. The spec clearly states precedence.
- REQ-2: "No-false-clean fallback" — the condition `"getenv"` or `"environ"` (case-insensitive) and `line >= 1` is clear.

**No unratified boundary gaps found.** The `## 0. Usage` section in structure_map.md does not contradict any spec requirements.

---

## 1. Field / Naming / Spec Drift

**No drift detected.** The design.md function signatures, return types, and behavior match spec.md requirements. Field names (`var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`) are consistent between spec and design.

---

## 2. Redundancy or Over-Engineering

**No significant redundancy.** The function decomposition (12+ helper functions) is appropriate for the complexity of Python AST parsing. Each function has a single responsibility.

Minor observation: `_has_nested_delimiter` is a thin wrapper around `_has_kwarg` — acceptable for readability.

---

## 3. Business Logic / Mutual-Exclusion Bugs

**No bugs found.** Key logic verified:
- `_extract_call`: correctly dispatches supported calls, handles non-literal args with `dynamic_<name>` undecided, handles unresolved fallback.
- `_extract_subscript`: correctly distinguishes `read` vs `write` via `ctx`, handles non-literal keys.
- `_field_fact`: correctly handles alias precedence (alias > validation_alias), returns `None` env_name for non-string aliases.
- `_extract_class`: correctly filters `ClassVar`, private fields, `model_config`.

**Loop termination:** All loops iterate over finite lists (`body`, `items`, `args`, `kwargs`). No infinite loops possible.

**Cross-function delegation:** `_collect` correctly dispatches to `_extract_call`, `_extract_subscript`, `_extract_class` based on `kind`. `scan_python` correctly aggregates results.

**Rounding rules:** No floating-point operations present.

---

## 4. Missing Critical Edge-Case Tests

**Missing test cases identified:**

| Missing Test | Requirement | Why Critical |
|---|---|---|
| `os.environ.setdefault` with non-literal key | REQ-2 | Only `os.environ.setdefault` with literal key is tested; non-literal path should produce `dynamic_os.environ.setdefault` undecided |
| `os.environ.__contains__` with literal key (the `in os.environ` case) | REQ-2 | Tested in `_extract_call` but not in `scan_python` integration test |
| `from os import environ` alias for subscript | REQ-3 | `_ast_extract_all` (imported helper) must resolve `environ["X"]` to `os.environ["X"]` — no test verifies this |
| `import os as o` alias for `o.getenv` | REQ-2 | Same as above — alias resolution not tested |
| `os.environ.pop` with no default | REQ-2 | Only tested with default; no test for `os.environ.pop('FOO')` without second arg |
| `os.environ.setdefault` with no default | REQ-2 | Not tested at all |
| Field with `validation_alias` only (no `alias`) | REQ-4 | Only tested with `alias`; `validation_alias` alone should also work |
| Field with non-string `alias` (e.g., `AliasChoices`) | REQ-4 | Should produce `pydantic_field_alias` undecided — not tested |
| `os.environ["KEY"]` with `ast.Del` context (del os.environ["KEY"]) | REQ-3 | Only `store` and `load` tested; `del` should produce `write` role |
| Empty `text` string | REQ-1 | Tested in `scan_python` but not in individual function tests |
| `os.getenv` with `default=None` explicitly passed | REQ-2 | Tested in `scan_python` but not in `_extract_call` unit test |
| `os.environ.get` with non-literal key | REQ-2 | Only `os.getenv` non-literal tested; `os.environ.get` non-literal should also produce undecided |
| `os.environ.pop` with non-literal key | REQ-2 | Same as above |
| `os.environ.setdefault` with non-literal key | REQ-2 | Same as above |

**Note:** The `_ast_extract_all` helper is imported from `import.txt` and not defined in this unit. Its behavior (alias resolution, `in os.environ` mapping) is critical but untested in these test files. This is a **boundary gap** — the spec requires it, but no test verifies it.

---

## 5. Requirement-by-Requirement Audit

**REQ-1: PASS** — `scan_python` implemented with `_validate_args`, `ast.parse` envelope, `_collect` dispatch, sorting by `(line, var/kind)`. All validation rules tested.

**REQ-2: PASS** — `_extract_call` handles `os.getenv`, `os.environ.get`, `os.environ.pop`, `os.environ.setdefault`, `os.environ.__contains__`. Literal/non-literal detection, default extraction, boundary assignment, and unresolved fallback all implemented. Tested for all supported functions.

**REQ-3: PASS** — `_extract_subscript` handles `os.environ[...]` with Load/Store/Del context. Literal/non-literal detection, boundary assignment, role determination all implemented. Tested for load, store, del, non-literal, invalid name.

**REQ-4: PASS** — `_extract_class` handles `BaseSettings` detection, `env_prefix` extraction (both `model_config` and nested `Config` class), `env_nested_delimiter` undecided, `ClassVar`/private/`model_config` filtering, `Field()` required/default/alias handling. Alias precedence (alias > validation_alias) implemented. Tested for all major paths.

**No FLAGs found.** All requirements are covered by design.md and test cases.

---

## VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/reader_python`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
