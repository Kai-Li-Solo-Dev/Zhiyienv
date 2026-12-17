# Unit Spec: `schema_core`

- **Module Path**: `zhiyienv/core/schema_core.py`
- **Layer**: Layer 0 (Zero I/O, Pure Python 3.11+ stdlib, Zero `env_var`-specific logic)
- **Dependencies**: None (stdlib only)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-SCH-01 (Single-Owner U3 Scale Constants & Valid Sets)**:
  - Export module-level constants:
    - `SCHEMA_VERSION: str = "1.0.0"`
    - `ENVELOPE_SOURCE: str = "zhiyienv"`
    - `MAX_WALKED_ENTRIES: int = 10_000`
    - `MAX_FILE_BYTES: int = 2 * 1024 * 1024`
    - `MAX_PACK_BYTES: int = 4096`
    - `MAX_PACK_LIST_ITEMS: int = 10`
    - `DOMAIN_TYPES: tuple[str, ...] = ("boundary_consumers", "boundary_providers", "boundary_blind_spots", "boundary_coverage")`
    - `FACT_ENVELOPE_STATUSES: frozenset[str] = frozenset({"open", "confirmed", "rejected", "needs-info"})`
    - `EXIT_OK = 0`, `EXIT_GATE_BLOCK = 1`, `EXIT_USAGE_ERROR = 2`, `EXIT_SYSTEM_ERROR = 3`

- **SPEC-SCH-02 (String Normalization & Hashing)**:
  - `normalize_snippet(text: str) -> str`: Reject non-string inputs with `ValueError`. Collapse any whitespace run (`\s+`) to a single space and strip leading/trailing whitespace. Return `""` for whitespace-only input.
  - `compute_fact_id(domain_type: str, contract_kind: str, file_path: str, enclosing_qualname: str, kind: str, key: str, ordinal: int = 0) -> str`:
    - Validate all 6 string fields are non-empty `str` (raise `ValueError` otherwise), and `ordinal` is an `int` >= 0 (not `bool`).
    - Compute `base = sha1(f"{domain_type}|{contract_kind}|{file_path}|{enclosing_qualname}|{kind}|{key}".encode("utf-8")).hexdigest()[:12]`.
    - If `ordinal == 0`, return `base`; if `ordinal > 0`, return `f"{base}#{ordinal}"`.
    - Physical line numbers MUST NEVER enter `compute_fact_id`.
  - `compute_expr_hash(norm_snippet: str) -> str`:
    - Require `isinstance(norm_snippet, str)` (raise `ValueError` otherwise).
    - Return `sha1(norm_snippet.encode("utf-8")).hexdigest()[:12]`.
  - `compute_decision_fp(fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str) -> str`:
    - Require all 6 fields to be non-empty `str` (raise `ValueError` otherwise).
    - Serialize canonical JSON `json.dumps({"approver": approver, "created_at": created_at, "expr_hash": expr_hash, "fact_id": fact_id, "reason": reason, "status": status}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`.
    - Return `sha256(canonical.encode("utf-8")).hexdigest()[:16]`.

- **SPEC-SCH-03 (Canonical Record Builders & Validators — Pure Dict Contracts)**:
  - `make_boundary_fact(domain_type: str, contract_kind: str, key: str, boundary: str, kind: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, origin: str = "static", ordinal: int = 0, metadata: dict | None = None) -> dict`:
    - Validate `domain_type` in `("boundary_consumers", "boundary_providers")`, non-empty `contract_kind`/`key`/`boundary`/`kind`/`file_path`/`enclosing_qualname`/`origin`, `line` is `int` >= 0 (not `bool`), `norm_snippet` is `str`.
    - Return dict with `fact_id`, `expr_hash`, `type` (`domain_type`), `contract_kind`, `key`, `boundary`, `kind`, `file`, `enclosing_qualname`, `line`, `norm_snippet`, `origin`, and `metadata` (shallow copy dict, default `{}`).
  - `make_blind_spot(contract_kind: str, rule_id: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, boundary: str, detail: str, ordinal: int = 0, runtime_evidence: list[dict] | None = None) -> dict`:
    - Validate required non-empty strings (`contract_kind`, `rule_id`, `file_path`, `enclosing_qualname`, `boundary`, `detail`), `line` is `int` >= 0 (not `bool`), `norm_snippet` is `str`.
    - Compute `fact_id = compute_fact_id("boundary_blind_spots", contract_kind, file_path, enclosing_qualname, rule_id, detail, ordinal)` and `expr_hash = compute_expr_hash(norm_snippet)`.
    - Return dict with `fact_id`, `expr_hash`, `type: "boundary_blind_spots"`, `contract_kind`, `rule_id`, `file`, `enclosing_qualname`, `line`, `norm_snippet`, `boundary`, `detail`, `runtime_evidence` (copied list, default `[]`).
  - `make_decision(fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str, decision_fp: str | None = None) -> dict`:
    - Compute expected `decision_fp` via `compute_decision_fp(...)`. If caller provides `decision_fp` and it does not match expected, raise `ValueError("decision_fp mismatch")`.
    - Return canonical dict `{fact_id, expr_hash, status, reason, approver, created_at, decision_fp}`.
  - `make_verdict(fact_id: str, contract_kind: str, key: str, boundary: str, verdict_kind: str, blocking: bool, rule_id: str, summary: str, evidence: list[str], confirmed_by: str, envelope_status: str, decision: dict | None = None) -> dict`:
    - Validate `confirmed_by` in `("rule", "unchecked")`, `envelope_status` in `FACT_ENVELOPE_STATUSES`, `blocking` is `bool`, non-empty `fact_id`/`contract_kind`/`key`/`boundary`/`verdict_kind`/`rule_id`/`summary`, and `evidence` is a `list` of `str`.
    - Return canonical dict.

- **SPEC-SCH-04 (Pack Budget & Zhiyi-Compatible FactEnvelope Builders)**:
  - `validate_pack_budget(pack: dict) -> dict`:
    - Require `isinstance(pack, dict)` (raise `ValueError` otherwise).
    - Check every top-level `list` value in `pack` has `len(v) <= MAX_PACK_LIST_ITEMS`; raise `ValueError` if exceeded.
    - Measure UTF-8 serialized byte length via `json.dumps(pack, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`; raise `ValueError` if `> MAX_PACK_BYTES`.
    - Return `{"valid": True, "bytes": byte_len}`.
  - `make_domain_envelope(domain_type: str, status: str, provider: str, unchecked: list[dict], pack: dict, facts: list[dict]) -> dict`:
    - Validate `domain_type` in `DOMAIN_TYPES`, `status` in `("ok", "partial", "unavailable")`, non-empty `provider`, `unchecked` and `facts` are lists, and `validate_pack_budget(pack)` passes.
    - Return `{type, status, provider, unchecked, pack, facts}`.
  - `make_fact_envelope(checked_scope: list[str], unchecked_scope: list[dict[str, str]], findings: list[dict], exit_status: str, packs: dict, verdicts: list[dict], coverage: dict) -> dict`:
    - Validate `exit_status` in `("clean", "gate_block", "usage_or_contract_error", "system_error")`.
    - Validate `checked_scope` is a `list` of non-empty `str`.
    - Validate `unchecked_scope` is a `list` of `dict` where every entry has non-empty `str` `"item"` and non-empty `str` `"reason"` (exact `Zhiyi` `fact_envelope_core.normalize_unchecked_scope` contract!).
    - Validate every finding in `findings` is a `dict` containing non-empty `logical_id`, non-empty `summary`, `evidence` as a `dict` (exact `Zhiyi` `fact_envelope_core.normalize_finding` contract!), `confirmed_by` in `("rule", "unchecked")`, and `status` in `FACT_ENVELOPE_STATUSES`.
    - Return `{source: ENVELOPE_SOURCE, schema_version: SCHEMA_VERSION, checked_scope, unchecked_scope, findings, exit_status, packs, verdicts, coverage}`.
