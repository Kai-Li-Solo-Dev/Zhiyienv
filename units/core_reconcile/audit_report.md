[PASS] kp-audit core_reconcile (108.8s)

0. Spec Self-Contradictions & Precision Traps:
- No internal contradictions found.
- `reconcile_boundaries` logic: `spec.md` requires "reconcile only those boundaries" if provided; `design.md` implements this via `_target_boundaries` which returns the provided list.
- `undecideds` synthesis: `spec.md` states `undecideds` are never synthesized into fake `(boundary, var)` verdicts. `design.md` enforces this by deriving `pairs` only from `facts` (where `role != "write"`), ensuring `_reconcile_one` is only called for existing variable-boundary pairs.
- `verdict_fingerprint` logic: `spec.md` requires sorting fingerprints ascending before joining; `design.md` implements `fps.sort()` followed by `"|".join(fps)`.

1. Field / Naming / Spec Drift:
- No drift detected. All inputs/outputs in `design.md` match `spec.md` requirements.

2. Redundancy or Over-Engineering:
- None. The separation of validation helpers (`_validate_reconcile_lists`, `_validate_reconcile_opts`) is standard for clean core logic.

3. Business Logic / Mutual-Exclusion Bugs:
- `_reconcile_one` logic: If `reads` is empty and `decls` is empty, the function returns `undecided` with `matching`. However, `pairs` (the input to `_reconcile_one`) is filtered from `facts`. Thus, `_reconcile_one` will only be called if `reads` or `decls` is non-empty. This correctly prevents the synthesis of `undecided` verdicts for variables that don't exist in any `fact`.
- `compute_exit_code`: Correctly handles `None` values in `coverage` by using `filter(None, ...)` before summing.
- `diff_inventories`: Correctly uses `set` operations on `(boundary, var)` tuples to handle duplicates and sorting.

4. Missing Critical Edge-Case Tests:
- `verdict_fingerprint`: Tests cover empty `finding_id`, whitespace `finding_id`, non-list `evidence`, and non-dict elements in `evidence`.
- `apply_decisions`: Tests cover no decisions, stale decisions, invalid inputs, and duplicate `finding_id` (last wins).
- `_build_runtime_mismatches`: Tests cover no rules, build/runtime only, public/secret only, and empty facts.
- `_case_both`: Tests cover default conflict (disjoint), aligned (same default), aligned (no default), and override logic.
- `_case_decls_only`: Tests cover `os_builtin`, `third_party_service`, `shadowed_by_undecided`, `repo_blind_spot`, and `unused_declaration`.
- `_case_reads_only`: Tests cover `os_builtin`, `required=True`, `required=False`, `required=None`, and `cli` mode optional allowed.
- `_target_boundaries`: Tests cover provided list, union from facts/undecideds, and empty inputs.
- `compute_exit_code`: Tests cover all four coverage keys, `None` values, `cov_total > bs_count`, and active/stale decision states.
- `diff_inventories`: Tests cover non-dict inputs, added/removed/unchanged, and duplicate variables.

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `verdict_fingerprint` implemented with correct `ValueError` triggers and fingerprint sorting/joining logic.
REQ-2: PASS - `apply_decisions` and `_attach_decision` correctly handle fingerprint staleness and metadata attachment without mutating original verdicts.
REQ-3: PASS - `reconcile` correctly orchestrates boundary selection, blind-spot detection, cross-boundary mismatch checks, and the MECE verdict logic for `reads`/`decls` combinations.
REQ-4: PASS - `compute_exit_code` correctly implements the `cov_total <= bs_count` and `aligned` OR `active_decision` logic.
REQ-5: PASS - `diff_inventories` correctly computes added/removed/unchanged sets using `(boundary, var)` tuples.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyienv/units/core_reconcile`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
