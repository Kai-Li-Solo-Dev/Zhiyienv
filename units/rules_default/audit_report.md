[PASS] kp-audit rules_default (91.2s)

0. Spec Self-Contradictions & Precision Traps:
- No internal contradictions found.
- The `is_test_path` logic in `design.md` correctly implements the `TEST_DIR_SEGMENTS` intersection and the basename suffix/prefix checks defined in `spec.md`.
- The `is_override_config_path` logic correctly handles the `.env.*.local` pattern which is slightly more complex than a simple suffix.
- `classify_compose_service` resolution order (Owners -> Test Tokens -> Build -> Image -> Default) is strictly followed in `design.md`.

1. Field / Naming / Spec Drift:
- No drift detected. `RULE_SET_NAME`, `RULE_SET_VERSION`, and all constant sets match between `spec.md` and `design.md`.

2. Redundancy or Over-Engineering:
- `_validate_compose_scalars` and `_validate_service_owners` are good for safety but could be simplified if the core engine is trusted; however, they are appropriate for a "fixed core" philosophy.

3. Business Logic / Mutual-Exclusion Bugs:
- `is_test_path` uses `parts[:-1]` for directory segments. If a file is in the root (e.g., `test_file.py`), `parts[:-1]` is empty, and it correctly falls back to the basename check.
- `classify_unsupported_file` order: Shell, Go, Terraform, then K8s. This is correct as K8s is the most specific (requires both directory and extension).

4. Missing Critical Edge-Case Tests:
- `is_test_path`: Missing a test case for a path that contains a test segment but is not a directory (e.g., `src/test_folder/file.py` vs `src/file_test.py`).
- `classify_unsupported_file`: Missing a test case for a path that matches both a shell suffix and a K8s directory (e.g., `k8s/script.sh`). The current design would return `unsupported_shell` first. This is a valid choice but should be noted.
- `_image_parts`: Missing a test case for an image with no tag and no registry (e.g., `alpine`).

5. Requirement-by-Requirement Audit:
REQ-1: PASS - All constants (`RULE_SET_NAME`, `RULE_SET_VERSION`, `DEFAULT_BOUNDARIES`, `FRONTEND_PREFIXES`, `BUILTIN_PREFIXES`, `BUILTIN_EXACT`, `KNOWN_INFRA_IMAGES`, `TEST_SERVICE_TOKENS`, `SECRET_SUBSTRINGS`) are defined in `spec.md` and used in `design.md`.
REQ-2: PASS - `is_builtin_var` and `is_frontend_var` implemented with correct `ValueError` checks and logic.
REQ-3: PASS - `is_test_path`, `is_override_config_path`, and `classify_unsupported_file` implemented with correct normalization and logic.
REQ-4: PASS - `classify_compose_service` and its helpers (`_validate_compose_scalars`, `_validate_service_owners`, `_image_parts`, `_is_known_infra`, `_classify_compose_image`) implemented with correct resolution order and logic.
REQ-5: PASS - `default_mismatch_rules` returns the correct dictionary structure.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/rules_default`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
