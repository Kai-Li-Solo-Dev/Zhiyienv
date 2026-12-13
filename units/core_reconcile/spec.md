# core_reconcile Specification

## Goal
Pure fixed-core reconciliation engine for `zhiyienv` (zero I/O, zero LLM, Python stdlib + `model` only). Never hardcodes project-specific boundary lists, OS built-in tables, or third-party image lists. Enforces all fixed core guarantees: total MECE verdicts, proven-clean only, evidence on every non-aligned verdict, blind-spot degradation to `undecided`, human `Decision` overlay with fingerprint staleness, CI exit-code computation, and baseline inventory diffing.

## Requirements
1. **Verdict fingerprint helper (`verdict_fingerprint`)**:
   - Input: `finding_id: str`, `evidence: list[dict]`.
   - Raise `ValueError` if `finding_id` is not a non-empty `str` (after `.strip()`) or `evidence` is not a `list` of `dict`.
   - Collect `str` `"fingerprint"` values from every dict in `evidence` that has one; if non-empty, sort them ascending and compute `norm_fingerprint("|".join(fps))`; otherwise compute `norm_fingerprint(finding_id.strip())`.
   - Return the 12-char lowercase hex fingerprint.

2. **Human Decision overlay (`apply_decisions`)**:
   - Inputs: `verdicts: list[dict]`, `decisions: list[dict]`.
   - Raise `ValueError` if `verdicts` or `decisions` is not a `list` of `dict`.
   - Index `decisions` by `d["finding_id"]` (last entry wins if duplicate `finding_id`).
   - For each verdict `v`, compute `cur_fp = verdict_fingerprint(v["finding_id"], v["evidence"])`.
   - If `v["finding_id"]` is in the decision index:
     - Let `state = "active"` if `d["fingerprint"] == cur_fp` else `"stale"`.
     - Attach `decision_info = {"status": d["status"], "reason": d["reason"], "state": state, "target_boundary": d.get("target_boundary")}` to a shallow copy of `v` under key `"decision"`.
     - **Never mutate `v["verdict"]`** (facts stay untouched; only `"decision"` metadata is attached).
   - Otherwise keep a shallow copy of `v` with `"decision": None`.
   - Return the new `list[dict]` in the original order.

3. **Core boundary-scoped reconciliation (`reconcile`)**:
   - Inputs: `facts: list[dict]`, `undecideds: list[dict]`, `coverage: dict`, `decisions: list[dict] | None = None`, `mismatch_rules: dict | None = None`, `reconcile_boundaries: list[str] | None = None`, `mode: str = "service"`.
   - Strict validation (raise `ValueError` on any violation):
     - `facts` and `undecideds` must be `list` of `dict`; `coverage` must be a `dict`.
     - `decisions` must be `None` or `list` of `dict`; `mismatch_rules` must be `None` or `dict`; `reconcile_boundaries` must be `None` or `list` of non-empty `str`; `mode` must be one of `"service"`, `"cli"`, or `"library"`.
   - Determine target boundaries: if `reconcile_boundaries` is provided, reconcile only those boundaries; otherwise reconcile all distinct boundaries present in `facts` and `undecideds`, sorted ascending.
   - Determine repo-wide blind spot: `has_repo_blind_spot = bool(coverage.get("unsupported")) or bool(coverage.get("partial_parse")) or bool(coverage.get("unreadable"))`.
   - Cross-boundary mismatch checks (when `mismatch_rules` is provided):
     - `build_boundaries` & `runtime_boundaries`: if a var has a `"declare"`/`"declare_commented"` fact in a build boundary and a `"read"` fact in a runtime boundary, with NO declaration in that runtime boundary → emit `make_verdict(var, runtime_boundary, "boundary_mismatch", evidence, "core.build_only_read_at_runtime", detail=...)`.
     - `public_boundaries` & `secret_substrings`: if a var in a public boundary contains any uppercase substring in `secret_substrings` → emit `make_verdict(var, public_boundary, "boundary_mismatch", evidence, "core.secret_in_public_boundary", detail=...)`.
   - Per-boundary reconciliation for each `(boundary, var)` discovered in non-`"write"` `facts` and not already emitted as `boundary_mismatch` (note: `undecideds` represent dynamic/unresolved accesses without a known static `var` name, so they are tracked separately via `coverage.undecided_count` and never synthesized into fake `(boundary, var)` verdicts):
     - Partition facts into `reads` (`role == "read"`), `decls` (`role in {"declare", "declare_commented"}`). (`role == "write"` alone does not trigger `missing_declaration`.)
     - Let `has_boundary_undecided = any(u.get("boundary") == boundary for u in undecideds)`.
      - **Case 1 (`reads` and `decls` both non-empty)**:
        - Check literal default conflict: collect non-`None` `"default"` strings from `reads` (`r_defs`) and from non-override `decls` (`is_override` is `False`, `d_defs`).
        - If both `r_defs` and `d_defs` are non-empty and `r_defs.isdisjoint(d_defs)` → emit `"default_conflict"` (`rule_id="core.default_conflict"`) with evidence `[reads[0], non_override_decls[0]]`.
        - Else if `len(d_defs) > 1` (conflicting literal defaults across multiple non-override declarations in the same boundary, e.g. `.env` vs `Dockerfile`) → emit `"default_conflict"` (`rule_id="core.default_conflict"`) with evidence `non_override_decls[:2]`.
        - Else → emit `"aligned"` (`rule_id="core.aligned"`) with evidence `[reads[0], decls[0]]`.
      - **Case 2 (`reads` non-empty, `decls` empty)**:
        - If `boundary == "os_builtin"`: emit `"aligned"` (`rule_id="core.os_builtin_implicit"`) with evidence `reads` (sorted by `(file, line)`), since OS/toolchain built-in variables are implicitly provided by the environment.
        - Otherwise compute `req`: `True` if any read has `required is True`; else `False` if all reads have `required is False`; else `None`.
        - If `mode in ("cli", "library")` and `req is False`: emit `"aligned"` (`rule_id="core.optional_read_allowed"`, `required=False`) with evidence `reads` (sorted by `(file, line)`), since optional env knobs with defaults are allowed in CLI/library mode.
        - Otherwise emit `"missing_declaration"` (`rule_id="core.missing_declaration"`, `required=req`) with evidence `reads` (sorted by `(file, line)`).
      - **Case 3 (`decls` non-empty, `reads` empty)**:
        - If `boundary == "os_builtin"`: emit `"aligned"` (`rule_id="core.os_builtin_implicit"`) with evidence `decls`, symmetric with Case 2 (OS/toolchain built-in variables declared in config/Dockerfile are consumed by the runtime/toolchain).
        - Else if `boundary == "third_party_service"`: emit `"aligned"` (`rule_id="core.third_party_implicit"`) with evidence `decls` (third-party container images such as postgres/redis consume their declared variables internally).
        - Else if `has_boundary_undecided`: emit `"undecided"` (`rule_id="core.shadowed_by_undecided"`, `detail="declared with no read in scanned files; marked undecided due to dynamic/unresolved reader in boundary"`) with evidence `decls` ONLY (never append other variables' `undecideds`, so `verdict_fingerprint` remains stable when unrelated dynamic readers change).
        - Else if `has_repo_blind_spot`: emit `"undecided"` (`rule_id="core.repo_blind_spot"`, `detail="declared with no read in scanned files; marked undecided due to unsupported/partial/unreadable files in repo"`) with evidence `decls`.
        - Else: emit `"unused_declaration"` (`rule_id="core.unused_declaration"`) with evidence `decls`.
   - Sort variable verdicts deterministically by `(boundary, var)`.
   - **Unified blind-spot verdicts** (so blind spots share the exact same `finding_id`, `fingerprint`, `decide`, and `stale` lifecycle as env vars):
     - For each item in `undecideds`, sorted deterministically by `(file, line, kind, snippet)`, count 1-based occurrence `n` per `(file, kind)` and emit a verdict dict:
       - `finding_id`: `f"blind_spot::{file}::{kind}#{n}"` (stable logical ID across line shifts)
       - `var`: `None`, `boundary`: `"blind_spot"`, `verdict`: `"undecided"`, `required`: `None`, `decision`: `None`
       - `evidence`: `[{"file": file, "line": line, "snippet": snippet, "fingerprint": u.get("fingerprint") or norm_fingerprint(snippet)}]`
       - `rule_id`: `f"core.blind_spot.{kind}"`
       - `detail`: `f"{reason}: {snippet}"` if `snippet` else `reason`
     - For each file-level blind spot in `coverage` across buckets `("unsupported", "unsupported file type")`, `("partial_parse", "partial parse")`, `("unreadable", "unreadable file")`, sorted ascending by path and deduplicated by `finding_id`, emit a verdict dict:
       - `finding_id`: `f"blind_spot::{path}"`
       - `var`: `None`, `boundary`: `"blind_spot"`, `verdict`: `"undecided"`, `required`: `None`, `decision`: `None`
       - `evidence`: `[{"file": path, "line": 1, "fingerprint": item.get("fingerprint") or norm_fingerprint(f"{path}:{rule}")}]`
       - `rule_id`: `f"core.blind_spot.{rule}"`
       - `detail`: `f"{label} ({rule})"`
   - Append these blind-spot verdicts after variable verdicts, then if `decisions` is provided, run `apply_decisions(verdicts, decisions)` before returning.
   - Return the final `list[dict]` of verdicts.

4. **Decision-aware CI exit code (`compute_exit_code`)**:
   - Inputs: `verdicts: list[dict]`, `coverage: dict`.
   - Raise `ValueError` if `verdicts` is not `list` of `dict` or `coverage` is not `dict`.
    - Return `0` iff:
      - every blind spot reported in `coverage` (`unreadable_count + undecided_count + unsupported_count + partial_parse_count`) is accounted for by `"blind_spot"` verdicts in `verdicts` (i.e., `cov_blind_spot_total <= count(v["boundary"] == "blind_spot")`), AND
      - every verdict `v` either has `v.get("verdict") == "aligned"` OR has an active human decision (`isinstance(v.get("decision"), dict) and v["decision"].get("state") == "active"`).
   - Otherwise return `1`.

5. **Baseline inventory diff (`diff_inventories`)**:
   - Inputs: `baseline_vars: dict[str, list[str]]`, `current_vars: dict[str, list[str]]`.
   - Raise `ValueError` if either input is not a `dict` mapping `str` to `list[str]`.
   - Compare `(boundary, var)` pairs across both maps.
   - Return `{"added": list[dict], "removed": list[dict], "unchanged_count": int}` where each item in `"added"` / `"removed"` is `{"boundary": b, "var": v}`, sorted ascending by `(boundary, var)`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Depends ONLY on `model` (`make_verdict`, `norm_fingerprint`) and Python stdlib.
- Never hardcodes any boundary names, OS built-in lists, or third-party image lists.
