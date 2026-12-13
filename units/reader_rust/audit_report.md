[PASS] kp-audit reader_rust (24.9s)

# Audit Report: reader_rust

## 0. Spec Self-Contradictions & Precision Traps

**No internal contradictions found.** The spec is consistent and well-defined. However:

- **Precision trap (minor):** The spec says `required = True` if `".unwrap()"` or `".expect("` appears on the line. This is a simple substring check that could match inside string literals or comments (though comments are already skipped). This is acceptable for a static analysis tool and matches the design doc.

**Verdict: No FLAG from this dimension.**

---

## 1. Field / Naming / Spec Drift

- **`make_fact` keys:** Spec says `make_fact` returns dict with keys `var`, `boundary`, `role`, `file`, `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`. Design doc examples only show subset `{var, boundary, kind, file, line, snippet, required, source_rule}`. The `kind` vs `role` naming is inconsistent (spec says `role`, design examples show `kind`). **Minor drift** - the design examples are incomplete but not contradictory.

- **`make_undecided` keys:** Spec says keys `kind`, `boundary`, `file`, `line`, `snippet`, `fingerprint`, `reason`. Design examples show `{kind, boundary, file, line, snippet, reason}` (missing `fingerprint`). **Minor drift** - design examples omit `fingerprint` but spec requires it.

**Verdict: No FLAG - these are documentation completeness issues, not contradictions.**

---

## 2. Redundancy or Over-Engineering

- **`_validate_scan_rust_args`** delegates to `_validate_extra_external` from `rules_default`. This is appropriate separation of concerns.
- **Four separate helper functions** (`_rust_runtime_fact`, `_rust_macro_fact`, `_rust_dynamic_undecided`, `_scan_rust_line`) is reasonable decomposition.
- **No over-engineering detected.**

**Verdict: PASS**

---

## 3. Business Logic / Mutual-Exclusion Bugs

- **Loop termination:** `scan_rust` iterates `text.splitlines()` which is safe for any input.
- **Cross-function reuse:** `_scan_rust_line` calls all three extraction functions independently. A line could match both runtime AND macro (e.g., `env::var("X").unwrap(); env!("Y");`). The design correctly handles this by appending both to `facts_out`.
- **Dynamic vs literal conflict:** The dynamic regex `r'(?:std::env::|env::)(?:var|var_os)\(\s*([^"\)\s][^\)]*)\)'` requires the first character after `(` to NOT be `"`. This correctly prevents matching literal strings. However, it could match `env::var(  "X")` (with spaces before the quote) - but the regex requires `[^"\)\s]` which would fail on space. **Correct.**
- **Rounding rules:** No rounding involved.
- **Boundary assignment for `option_env!`:** Always `container_build` unless builtin. This is a design choice from `rules_default` - consistent.

**Verdict: PASS**

---

## 4. Missing Critical Edge-Case Tests

Checking each validation rule and boundary:

| Rule/Boundary | Tested? | Evidence |
|---|---|---|
| `rel_path` empty string | ✅ | `cases__validate_scan_rust_args.json` - `rel_path_empty_string` |
| `rel_path` whitespace only | ✅ | `rel_path_whitespace_only` |
| `rel_path` wrong type (int) | ✅ | `rel_path_wrong_type_int` |
| `rel_path` None | ✅ | `rel_path_none` |
| `text` None | ✅ | `text_wrong_type_none` |
| `text` int | ✅ | `text_wrong_type_int` |
| `text` list | ✅ | `text_wrong_type_list` |
| `base_boundary` empty | ✅ | `base_boundary_empty_string` |
| `base_boundary` whitespace | ✅ | `base_boundary_whitespace_only` |
| `base_boundary` wrong type | ✅ | `base_boundary_wrong_type_int` |
| `extra_external` not a list | ✅ | `extra_external_not_a_list` |
| `extra_external` element wrong type | ✅ | `extra_external_element_wrong_type` |
| Empty text | ✅ | `empty_text_valid`, `empty_text_returns_empty_result` |
| Whitespace-only text | ✅ | `whitespace_only_text_returns_empty` |
| Comment lines skipped | ✅ | `comment_line_skipped`, `only_line_comments_are_skipped` |
| Runtime `env::var` literal | ✅ | Multiple cases |
| Runtime `env::var_os` literal | ✅ | `var_os_literal_matches` |
| Runtime `.unwrap()` → required=True | ✅ | `env_var_unwrap_required_true` |
| Runtime `.expect(` → required=True | ✅ | `std_env_var_expect_required_non_builtin` |
| Runtime no unwrap/expect → required=False | ✅ | `env_var_without_unwrap_or_expect_required_false` |
| Builtin var → `os_builtin` boundary | ✅ | `builtin_path_boundary_os_builtin` |
| Invalid env name → None | ✅ | `invalid_env_name_returns_none` (both runtime and macro) |
| Dynamic name → undecided | ✅ | `env_var_dynamic_name`, `dynamic_env_call_undecided` |
| `env!` macro | ✅ | `env_macro_non_builtin_base_boundary_required` |
| `option_env!` macro → `container_build` | ✅ | `option_env_non_builtin_container_build_optional` |
| `option_env!` with `.expect()` stays optional | ✅ | `option_env_with_expect_stays_optional` |
| `extra_external` promotes to `os_builtin` | ✅ | `extra_external_custom_builtin_boundary` |
| Sorting by (line, var/kind) | ✅ | `sort_facts_by_line_then_var` |
| Runtime + macro on same line | ✅ | `runtime_and_macro_on_same_line` |
| Custom `base_boundary` preserved | ✅ | `custom_base_boundary_preserved` |
| No env call → empty | ✅ | `no_env_call_returns_none`, `plain_call_no_env_returns_empty` |

**All critical edge cases are covered.** No missing tests detected.

**Verdict: PASS**

---

## 5. Requirement-by-Requirement Audit

### REQ-1: Top-level entry (`scan_rust`)
- **PASS** - `scan_rust` function defined with correct signature, validation via `_validate_scan_rust_args`, returns `{"facts": list, "undecided": list, "partial_parse": []}`, sorted by `(line, var/kind)`. Line comments skipped. `ValueError` raised for invalid args. All tested.

### REQ-2: Runtime `env::var` / `env::var_os` extraction
- **PASS** - Regex matches `(?:std::env::|env::)(var|var_os)\(\s*"([^"]+)"\s*\)`. `is_valid_env_name` check. Boundary assignment: `os_builtin` if builtin else `base_boundary`. `required=True` if `.unwrap()` or `.expect(` on line. `make_fact` with `source_rule="rust_env"`. All tested.

### REQ-3: Compile-time `env!` / `option_env!` macro extraction
- **PASS** - Regex matches `(option_env|env)!\(\s*"([^"]+)"\s*\)`. `is_valid_env_name` check. Boundary: `os_builtin` if builtin, `container_build` if `option_env`, else `base_boundary`. `required = (macro == "env")`. `make_fact` with `source_rule=f"{macro}!"`. All tested.

### REQ-4: Dynamic Rust env call detection
- **PASS** - Regex matches `(?:std::env::|env::)(?:var|var_os)\(\s*([^"\)\s][^\)]*)\)`. `make_undecided("dynamic_rust_env", base_boundary, ...)` with `reason="non-literal env var name"`. All tested.

**All requirements are fully covered by design and tests.**

---

## VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/reader_rust`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
