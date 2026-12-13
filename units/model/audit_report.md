[PASS] kp-audit model (28.8s)

REQ-1: PASS - Constants and helpers are fully specified in spec.md/design.md; `is_valid_env_name`, `is_valid_fingerprint`, `norm_fingerprint`, and `require` have matching validation/error cases in cases_*.json.

REQ-2: PASS - `split_inline_comment` quote/escape/whitespace rules are explicitly defined in design.md and covered by cases for quoted, unclosed, escaped, tab, index-0, and invalid-type branches.

REQ-3: PASS - `extract_substitution_vars`, `collect_vars`, `read_substitution_at`, and `find_matching_brace` match the spec’s nested/unclosed/escaped-dollar rules and have corresponding cases.

REQ-4: PASS - `make_fact` validation order, cross-field `write`/`required` rule, stripping rules, fingerprinting, and returned keys are specified and tested, including order-sensitive failures.

REQ-5: PASS - `make_undecided` validation, stripping, fingerprinting, and error branches are specified and covered by cases.

REQ-6: PASS - `make_verdict` validation order, non-aligned evidence requirement, `finding_id` construction, stripping, and returned keys are specified and tested.

REQ-7: PASS - `make_decision` fingerprint/status validation and `assigned_boundary` mutual-exclusion rule are specified and tested.

REQ-8: PASS - `make_coverage` and `make_provenance` normalization, sorting/deduplication, record validation, and error branches are specified and covered by cases.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/model`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
