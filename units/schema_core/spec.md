# Unit Spec: `schema_core`

- **Module Path**: `zhiyienv/core/schema_core.py`
- **Layer**: Layer 0 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: None
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-SCH-01 (Constants)**:
  - `SCHEMA_VERSION = "1.0.0"`, `ENVELOPE_SOURCE = "zhiyienv"`, `MAX_WALKED_ENTRIES = 10_000`, `MAX_FILE_BYTES = 2 * 1024 * 1024`
  - `FACT_ENVELOPE_STATUSES = frozenset({"open", "confirmed", "rejected", "needs-info"})`
  - `TARGET_KINDS = frozenset({"repo_target", "external_binary", "dynamic_target"})`
  - `EXIT_OK = 0`, `EXIT_GATE_BLOCK = 1`, `EXIT_USAGE_ERROR = 2`, `EXIT_SYSTEM_ERROR = 3`
- **SPEC-SCH-02 (Hashing & Normalization)**:
  - `normalize_snippet(text: str) -> str`
  - `compute_fact_id(fact_type: str, file_path: str, enclosing_qualname: str, kind: str, key: str, ordinal: int = 0) -> str`: SHA-1[:12] over `f"{fact_type}|{file_path}|{enclosing_qualname}|{kind}|{key}"`, appending `f"#{ordinal}"` when `ordinal > 0`. Line number MUST NEVER enter `fact_id`.
  - `compute_expr_hash(norm_snippet: str) -> str`: SHA-1[:12].
  - `compute_decision_fp(fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str) -> str`: SHA-256[:16] of canonical JSON.
- **SPEC-SCH-03 (Record Builders — Pure Dicts)**:
  - `make_consumer(key: str, scope_id: str, kind: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, had_default: bool = False, default: object = None, origin: str = "static", ordinal: int = 0, metadata: dict | None = None) -> dict`
  - `make_provider(key: str, scope_id: str, kind: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, default: object = None, origin: str = "static", ordinal: int = 0, metadata: dict | None = None) -> dict`
  - `make_launch_edge(source_scope: str, target_kind: str, target_ref: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, inherits_env: bool = True, ordinal: int = 0) -> dict`: validate `target_kind in TARGET_KINDS`, non-empty `source_scope`, `target_ref`, `file_path`, `enclosing_qualname`, `isinstance(inherits_env, bool)`.
  - `make_blind_spot(rule_id: str, scope_id: str, file_path: str, enclosing_qualname: str, line: int, norm_snippet: str, detail: str, ordinal: int = 0, runtime_evidence: list[dict] | None = None) -> dict`
  - `make_decision(fact_id: str, expr_hash: str, status: str, reason: str, approver: str, created_at: str, decision_fp: str | None = None) -> dict`
  - `make_verdict(fact_id: str, key: str, scope_id: str, verdict_kind: str, blocking: bool, rule_id: str, summary: str, evidence: list[str], confirmed_by: str, envelope_status: str, decision: dict | None = None) -> dict`
