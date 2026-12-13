# model Specification

## Goal
Pure fixed-core data contract unit for `zhiyienv` (zero I/O, zero LLM, Python stdlib only). Defines the core immutable invariants and strictly validated Fail-Closed constructors for `Fact`, `Undecided`, `Verdict`, `Decision`, `Coverage`, and `Provenance` dicts, plus `is_valid_env_name`, `norm_fingerprint`, and quote-aware `.env` / `${VAR}` parsing helpers. Contains **zero** hardcoded project-specific boundary enums, built-in env lists, or third-party image tables (those belong to swappable rule-set modules).

## Requirements
1. **Core Constants, Name Validation & Fingerprinting (`ROLES`, `VERDICTS`, `DECISION_STATUSES`, `is_valid_env_name`, `norm_fingerprint`, `is_valid_fingerprint`)**:
   - Export module constants:
     - `ROLES = frozenset({"read", "write", "declare", "declare_commented"})`
     - `VERDICTS = frozenset({"aligned", "missing_declaration", "unused_declaration", "default_conflict", "boundary_mismatch", "undecided"})`
     - `DECISION_STATUSES = frozenset({"accepted", "external", "ignored_optional", "assigned_boundary"})`
   - `is_valid_env_name(name: str) -> bool`: return `True` iff `isinstance(name, str)` and `name` matches `^[A-Za-z_][A-Za-z0-9_]*$`. Return `False` for non-`str` or invalid strings.
   - `is_valid_fingerprint(value: str) -> bool`: return `True` iff `isinstance(value, str)` and `value` matches `^[0-9a-f]{12}$`.
   - `norm_fingerprint(text: str) -> str`: raise `ValueError` if `not isinstance(text, str)`. Collapse all whitespace runs (`" ".join(text.split())`), encode as UTF-8, and return the first 12 lowercase hex characters of SHA-256.

2. **Quote-aware `.env` inline comment splitter (`split_inline_comment`)**:
   - Input: `value: str`. Raise `ValueError` if `not isinstance(value, str)`.
   - A `#` starts an inline comment only when: (a) outside single/double quotes (where quotes only open at the start of the value after optional leading whitespace), (b) not escaped by an odd number of immediately preceding backslashes, and (c) immediately preceded by whitespace (`ch.isspace()`).
   - Return `(value_part, comment_part)`: if a comment is found, `value_part` is `value[:idx].rstrip()` and `comment_part` is `value[idx:]` (including `#`); otherwise `(value, None)`.

3. **Shell/dotenv substitution extractor (`extract_substitution_vars`)**:
   - Input: `value: str`. Raise `ValueError` if `not isinstance(value, str)`.
   - Strip outer whitespace. If wrapped in matching single quotes (`'...'` with `len >= 2`), return `[]` (no expansion inside single quotes).
   - Ignore `$` preceded by an odd number of backslashes (`\$`).
   - Extract variable names from both `$VAR` and braced `${VAR}` / `${VAR:-default}` / `${VAR:+alt}` / `${VAR:=def}` / `${VAR:?err}`, including nested substitutions inside defaults (e.g. `${A:-${B}}` yields `["A", "B"]`). Unclosed `${...` with no matching `}` yields no variable for that brace.
   - Return unique variable names matching `^[A-Za-z_][A-Za-z0-9_]*$` in order of first appearance.

4. **Validated `Fact` constructor (`make_fact`)**:
   - Inputs: `var: str`, `boundary: str`, `role: str`, `file: str`, `line: int`, `snippet: str`, `required: bool | None = None`, `default: str | None = None`, `service: str | None = None`, `is_override: bool = False`, `source_rule: str = ""`.
   - Strict validation (raise `ValueError` on any violation):
     - `is_valid_env_name(var)` must be `True`.
     - `boundary` is a non-empty `str` (after `.strip()`). (Open string — boundary taxonomies live in swappable rule sets, not hardcoded here.)
     - `role in ROLES`.
     - `file` is a non-empty `str` (after `.strip()`).
     - `line` is `int` and not `bool` (`isinstance(line, int) and not isinstance(line, bool)`) and `line >= 1`.
     - `snippet` is `str`; `source_rule` is `str`.
     - `required` is `None` or `bool`.
     - `default` is `None` or `str`.
     - `service` is `None` or non-empty `str` (after `.strip()`).
     - `is_override` is `bool`.
     - Cross-field rule: if `role == "write"`, `required` must be `None`.
   - Compute `fingerprint = norm_fingerprint(snippet)`.
   - Return normalized `dict` with keys: `var`, `boundary` (stripped), `role`, `file` (stripped), `line`, `snippet`, `fingerprint`, `required`, `default`, `service`, `is_override`, `source_rule`.

5. **Validated `Undecided` constructor (`make_undecided`)**:
   - Inputs: `kind: str`, `boundary: str`, `file: str`, `line: int`, `snippet: str`, `reason: str = ""`.
   - Strict validation (raise `ValueError` on any violation):
     - `kind`, `boundary`, and `file` are non-empty `str` (after `.strip()`).
     - `line` is `int` (not `bool`) and `line >= 1`.
     - `snippet` and `reason` are `str`.
   - Compute `fingerprint = norm_fingerprint(snippet)`.
   - Return normalized `dict` with keys: `kind` (stripped), `boundary` (stripped), `file` (stripped), `line`, `snippet`, `fingerprint`, `reason`.

6. **Validated `Verdict` constructor (`make_verdict`)**:
   - Inputs: `var: str`, `boundary: str`, `verdict: str`, `evidence: list[dict]`, `rule_id: str`, `detail: str = ""`, `required: bool | None = None`, `decision: dict | None = None`.
   - Strict validation (raise `ValueError` on any violation):
     - `is_valid_env_name(var)` must be `True`.
     - `boundary` and `rule_id` are non-empty `str` (after `.strip()`).
     - `verdict in VERDICTS`.
     - `detail` is `str`; `required` is `None` or `bool`.
     - `evidence` is a `list` where every item is a `dict`.
     - `decision` is `None` or `dict`.
     - Cross-field rule: if `verdict != "aligned"`, `evidence` must be non-empty.
   - Compute `finding_id = f"{boundary.strip()}::{var}"`.
   - Return normalized `dict` with keys: `finding_id`, `var`, `boundary` (stripped), `verdict`, `evidence`, `rule_id` (stripped), `detail`, `required`, `decision`.

7. **Validated `Decision` constructor (`make_decision`)**:
   - Inputs: `finding_id: str`, `fingerprint: str`, `status: str`, `reason: str`, `target_boundary: str | None = None`.
   - Strict validation (raise `ValueError` on any violation):
     - `finding_id` and `reason` are non-empty `str` (after `.strip()`).
     - `is_valid_fingerprint(fingerprint)` must be `True`.
     - `status in DECISION_STATUSES`.
     - Cross-field rule: if `status == "assigned_boundary"`, `target_boundary` must be a non-empty `str` (after `.strip()`); otherwise `target_boundary` must be `None`.
   - Return normalized `dict` with keys: `finding_id` (stripped), `fingerprint`, `status`, `reason` (stripped), `target_boundary` (`None` or stripped `str`).

8. **Validated `Coverage` & `Provenance` constructors (`make_coverage`, `make_provenance`)**:
   - `make_coverage(scanned: list[str], excluded: list[dict], unsupported: list[dict], partial_parse: list[dict], unreadable: list[dict], undecided_count: int = 0) -> dict`:
     - `scanned`: `list` of non-empty `str` (deduplicated and sorted).
     - `excluded`: `list` of `dict`, each having non-empty `str` keys `"path"` and `"rule"`.
     - `unsupported`: `list` of `dict`, each having non-empty `str` keys `"path"` and `"rule"` (files present in repo with no reader, e.g. `.sh`, K8s YAML).
     - `partial_parse`: `list` of `dict`, each having non-empty `str` keys `"path"` and `"reason"` (files parsed only partially due to syntax outside reader subset).
     - `unreadable`: `list` of `dict`, each having non-empty `str` keys `"path"` and `"error"`.
     - `undecided_count`: `int` (not `bool`) and `>= 0`.
     - Return normalized `dict` with keys: `scanned_count`, `excluded_count`, `unsupported_count`, `partial_parse_count`, `unreadable_count`, `undecided_count`, `scanned`, `excluded`, `unsupported`, `partial_parse`, `unreadable`.
   - `make_provenance(tool_version: str, rule_sets: dict[str, str], readers: list[str]) -> dict`:
     - `tool_version`: non-empty `str` (after `.strip()`).
     - `rule_sets`: `dict` mapping non-empty `str` rule-set name to non-empty `str` version.
     - `readers`: `list` of non-empty `str` reader names (deduplicated and sorted).
     - Return normalized `dict` with keys: `tool_version` (stripped), `rule_sets` (sorted by key), `readers`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`hashlib`, `re`).
- Zero hardcoded boundary taxonomies, OS built-in env lists, toolchain prefixes, or third-party container tables — those live exclusively in swappable rule-set units (`rules_default`).
