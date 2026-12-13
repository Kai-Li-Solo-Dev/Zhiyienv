[PASS] kp-audit cli (106.5s)

0. Spec Self-Contradictions & Precision Traps:
- `spec.md` REQ-1: The `decide` subcommand description lists `--boundary <name>`, but the return dictionary key is `target_boundary`. While the `design.md` implementation correctly maps the flag `--boundary` to the key `target_boundary`, the naming discrepancy between the flag name and the internal key is a minor precision trap.
- `spec.md` REQ-3: `format_report` specifies "Up to the first 20 non-aligned verdicts". `design.md` uses a constant `MAX_TEXT_ITEMS` which is not explicitly defined in the `design.md` constants section.
VERDICT: PASS

1. Field / Naming / Spec Drift:
- No significant drift. `target_boundary` is consistently used as the internal key for the `--boundary` flag across `spec.md` and `design.md`.

2. Redundancy or Over-Engineering:
- The `_summarize` logic uses complex tuple comparisons to handle the "unresolved" logic (e.g., `(vd, st == "active") == ("undecided", False)`). While dense, this is the most direct way to implement the specific mutual-exclusion rules defined in `spec.md` REQ-2 without multiple nested `if` statements.

3. Business Logic / Mutual-Exclusion Bugs:
- `_summarize` logic for `drift`: `(vd not in ("aligned", "undecided"), st == "active") == (True, False)`.
  - If `vd` is `missing_declaration` and `st` is `active`: `(True, True) == (True, False)` -> `False` (Correct: active decisions don't count as drift).
  - If `vd` is `missing_declaration` and `st` is `None`: `(True, False) == (True, False)` -> `True` (Correct: no decision counts as drift).
- `_summarize` logic for `undecided`: `(vd, st == "active") == ("undecided", False)`.
  - If `vd` is `undecided` and `st` is `active`: `(undecided, True) == (undecided, False)` -> `False` (Correct: active decisions don't count as undecided).
  - If `vd` is `undecided` and `st` is `None`: `(undecided, False) == (undecided, False)` -> `True` (Correct: no decision counts as undecided).

4. Missing Critical Edge-Case Tests:
- `_parse_flags`: Test case for `["--status"]` (missing value) is present.
- `_parse_flags`: Test case for `["--json", "extra"]` (where `extra` becomes a positional) is present.
- `_parse_simple`: Test case for `["repo", "--json", "extra"]` (where `extra` causes a positional count error) is present.
- `_run_decide`: Test case for `finding_not_found` is present.
- `_run_clear`: `spec.md` does not require a "not found" error for `clear`, and `design.md` correctly implements it as a no-op (filtering out a non-existent ID).

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `parse_argv` is fully implemented via `_validate_argv`, `_parse_flags`, `_parse_simple`, `_parse_decide`, and `_parse_clear`.
REQ-2: PASS - `analyze_repo` correctly dispatches to code/config readers, handles `base_boundary` logic, enriches unsupported files with fingerprints, and computes summary/exit codes.
REQ-3: PASS - `format_report` handles JSON/Text branching; `_format_text` implements the 20-item limit, hint logic, and cause-line logic.
REQ-4: PASS - `run_cli` and `main` handle the full lifecycle, including `ValueError` catching and exit code propagation.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/cli`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
