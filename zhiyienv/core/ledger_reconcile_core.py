"""Layer 2 reconciliation core for env consumers, providers, traces, and decisions."""

from os.path import basename

from zhiyienv.core.execution_graph_core import provider_reaches_consumer, scope_launches_external
from zhiyienv.core.rules_core import (
    ALLOWED_DECISION_STATUSES,
    ALLOWED_MODES,
    is_frontend_build_key,
    is_os_builtin_key,
)
from zhiyienv.core.schema_core import compute_decision_fp, compute_fact_id, make_verdict

_TRACE_REQUIRED_FIELDS = (
    "key",
    "caller_file",
    "caller_line",
    "caller_qualname",
    "origin_kind",
    "was_set",
    "has_default",
    "default_value",
)
_ALLOWED_ORIGIN_KINDS = frozenset({"repo_code", "third_party_sdk", "stdlib_or_runner"})

def _validate_trace_types(rec: dict, idx: int) -> str | None:
    for field in ("key", "caller_file", "caller_qualname"):
        if not isinstance(rec[field], str):
            return f"trace[{idx}]: '{field}' must be str"
    if type(rec["caller_line"]) is not int:
        return f"trace[{idx}]: 'caller_line' must be int"
    if not isinstance(rec["was_set"], bool):
        return f"trace[{idx}]: 'was_set' must be bool"
    if not isinstance(rec["has_default"], bool):
        return f"trace[{idx}]: 'has_default' must be bool"
    return None

def _validate_trace_record(rec: dict, idx: int) -> str | None:
    if not isinstance(rec, dict):
        return f"trace[{idx}]: record must be a dict"
    if not all(f in rec for f in _TRACE_REQUIRED_FIELDS):
        return f"trace[{idx}]: missing required fields"
    if rec["origin_kind"] not in _ALLOWED_ORIGIN_KINDS:
        return f"trace[{idx}]: invalid origin_kind '{rec['origin_kind']}'"
    return _validate_trace_types(rec, idx)

def _build_runtime_consumer(rec: dict, strict_third_party_env: bool) -> dict:
    caller_file = rec["caller_file"]
    caller_qualname = rec["caller_qualname"]
    key = rec["key"]
    origin_kind = rec["origin_kind"]
    was_set = rec["was_set"]
    advisory = origin_kind == "third_party_sdk" and not was_set and not strict_third_party_env
    return {
        "fact_id": compute_fact_id("runtime_consumer", caller_file, caller_qualname, "runtime_trace", key),
        "key": key, "scope_id": f"file:{caller_file}", "kind": "runtime_trace",
        "file_path": caller_file, "caller_file": caller_file, "line": rec["caller_line"],
        "enclosing_qualname": caller_qualname, "origin_kind": origin_kind, "was_set": was_set,
        "had_default": rec["has_default"], "default": rec["default_value"],
        "advisory": advisory, "origin": "runtime_trace",
    }

def parse_trace_bundle(raw_bundle: dict, strict_third_party_env: bool = False) -> dict:
    if not isinstance(raw_bundle, dict):
        return {"runtime_consumers": [], "trace_errors": ["trace bundle must be a dict"]}
    records = raw_bundle.get("records", raw_bundle.get("traces", []))
    if not isinstance(records, list):
        return {"runtime_consumers": [], "trace_errors": ["trace records must be a list"]}
    consumers: list[dict] = []
    errors: list[str] = []
    for idx, rec in enumerate(records):
        err = _validate_trace_record(rec, idx)
        if err:
            errors.append(err)
        elif rec.get("origin_kind") != "stdlib_or_runner":
            consumers.append(_build_runtime_consumer(rec, strict_third_party_env))
    return {"runtime_consumers": consumers, "trace_errors": errors}

def _to_runtime_evidence(rc: dict) -> dict:
    return {
        "key": rc.get("key", ""), "file_path": rc.get("file_path", ""),
        "line": rc.get("line", 0), "enclosing_qualname": rc.get("enclosing_qualname", ""),
        "origin_kind": rc.get("origin_kind", ""), "was_set": rc.get("was_set", False),
        "advisory": rc.get("advisory", False),
    }

def attach_runtime_evidence(blind_spots: list[dict], runtime_consumers: list[dict]) -> list[dict]:
    by_file: dict[str, list[dict]] = {}
    for rc in runtime_consumers:
        by_file.setdefault(rc.get("file_path", ""), []).append(_to_runtime_evidence(rc))
    result: list[dict] = []
    for bs in blind_spots:
        copy = dict(bs)
        existing = list(copy.get("runtime_evidence", []))
        existing.extend(by_file.get(copy.get("file_path", ""), []))
        copy["runtime_evidence"] = existing
        result.append(copy)
    return result

def _validate_single_decision(rec: dict, idx: int) -> tuple[dict | None, str | None]:
    if not isinstance(rec, dict):
        return None, f"decision[{idx}]: record must be a dict"
    status = rec.get("status", "")
    if status not in ALLOWED_DECISION_STATUSES:
        return None, f"decision[{idx}]: invalid status '{status}'"
    fact_id = rec.get("fact_id", "")
    try:
        expected_fp = compute_decision_fp(
            fact_id, rec.get("expr_hash", ""), status,
            rec.get("reason", ""), rec.get("approver", ""), rec.get("created_at", ""),
        )
    except ValueError as exc:
        return None, f"decision[{idx}]: {exc}"
    if rec.get("decision_fp") != expected_fp:
        return None, f"decision[{idx}]: decision_fp mismatch for {fact_id}"
    return rec, None

def validate_decision_records(raw_records: list[dict]) -> list[list]:
    valid: list[dict] = []
    errors: list[str] = []
    for idx, rec in enumerate(raw_records):
        item, err = _validate_single_decision(rec, idx)
        if err is not None:
            errors.append(err)
        elif item is not None:
            valid.append(item)
    return [valid, errors]

def _is_exempt_key(key: str) -> bool:
    return is_os_builtin_key(key) or is_frontend_build_key(key)

def _is_test_file(file_path: str) -> bool:
    name = basename(file_path).lower()
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    parts = file_path.replace("\\", "/").lower().split("/")
    return "tests" in parts or "test" in parts

def _overlay_decision(
    verdict: dict, fact: dict, decision_map: dict[str, dict], stale: list[dict], used_ids: set[str]
) -> dict:
    fact_id = fact.get("fact_id", "")
    dec = decision_map.get(fact_id)
    if dec is None:
        return verdict
    used_ids.add(fact_id)
    if dec.get("expr_hash") != fact.get("expr_hash"):
        stale.append(dec)
        return verdict
    return {
        **verdict, "blocking": False, "confirmed_by": "rule",
        "envelope_status": "confirmed", "decision": dec,
    }

def _find_default_conflict(consumer: dict, providers: list[dict]) -> dict | None:
    if not consumer.get("had_default"):
        return None
    c_default = consumer.get("default")
    for p in providers:
        p_val = p.get("value") if p.get("value") is not None else p.get("default")
        if p_val is not None and p_val != c_default:
            return p
    return None

def _is_missing_blocking(consumer: dict, mode: str, strict_test_env: bool) -> bool:
    if consumer.get("advisory"):
        return False
    if consumer.get("had_default") and mode == "cli":
        return False
    if _is_test_file(consumer.get("file_path", "")) and not strict_test_env:
        return False
    return True

def _missing_verdict(consumer: dict, mode: str, strict_test_env: bool) -> dict:
    key = consumer.get("key", "")
    file_path = consumer.get("file_path", "")
    line = consumer.get("line", 0)
    blocking = _is_missing_blocking(consumer, mode, strict_test_env)
    return make_verdict(
        fact_id=consumer.get("fact_id", ""), key=key,
        scope_id=consumer.get("scope_id", "unknown"),
        verdict_kind="missing_provider", blocking=blocking, rule_id="LRC-MISSING-PROVIDER",
        summary=f"Consumer {key} has no reaching provider",
        evidence=[f"{file_path}:{line}"], confirmed_by="rule",
        envelope_status="open" if blocking else "needs-info",
    )

def _conflict_verdict(consumer: dict, provider: dict) -> dict:
    key = consumer.get("key", "")
    c_loc = f"{consumer.get('file_path', '')}:{consumer.get('line', 0)}"
    p_loc = f"{provider.get('file_path', '')}:{provider.get('line', 0)}"
    return make_verdict(
        fact_id=consumer.get("fact_id", ""), key=key,
        scope_id=consumer.get("scope_id", "unknown"),
        verdict_kind="default_conflict", blocking=True, rule_id="LRC-DEFAULT-CONFLICT",
        summary=f"Default conflict for {key} between consumer and provider",
        evidence=[c_loc, p_loc], confirmed_by="rule", envelope_status="open",
    )

def _matching_providers(consumer: dict, providers: list[dict], exec_graph: dict) -> list[dict]:
    key = consumer.get("key", "")
    return [p for p in providers if p.get("key") == key and provider_reaches_consumer(exec_graph, p, consumer)]

def _eval_consumer(
    consumer: dict, providers: list[dict], exec_graph: dict, mode: str, strict_test_env: bool
) -> dict | None:
    if _is_exempt_key(consumer.get("key", "")):
        return None
    matched = _matching_providers(consumer, providers, exec_graph)
    if not matched:
        return _missing_verdict(consumer, mode, strict_test_env)
    conflict = _find_default_conflict(consumer, matched)
    if conflict is not None:
        return _conflict_verdict(consumer, conflict)
    return None

def _unused_verdict(provider: dict, has_blind_spots: bool) -> dict:
    key = provider.get("key", "")
    file_path = provider.get("file_path", "")
    line = provider.get("line", 0)
    return make_verdict(
        fact_id=provider.get("fact_id", ""), key=key,
        scope_id=provider.get("scope_id", "unknown"),
        verdict_kind="unused_provider", blocking=not has_blind_spots,
        rule_id="LRC-UNUSED-PROVIDER", summary=f"Provider {key} has no reaching consumer",
        evidence=[f"{file_path}:{line}"],
        confirmed_by="unchecked" if has_blind_spots else "rule",
        envelope_status="needs-info" if has_blind_spots else "open",
    )

def _eval_provider(
    provider: dict, consumers: list[dict], exec_graph: dict, has_blind_spots: bool
) -> dict | None:
    key = provider.get("key", "")
    if _is_exempt_key(key) or scope_launches_external(exec_graph, provider.get("scope_id", "")):
        return None
    for c in consumers:
        if c.get("key") == key and provider_reaches_consumer(exec_graph, provider, c):
            return None
    return _unused_verdict(provider, has_blind_spots)

def _eval_blind_spot(bs: dict) -> dict:
    file_path = bs.get("file_path", "")
    line = bs.get("line", 0)
    return make_verdict(
        fact_id=bs.get("fact_id", ""), key=bs.get("key") or bs.get("rule_id", "blind_spot"),
        scope_id=bs.get("scope_id", "unknown"), verdict_kind="blind_spot", blocking=True,
        rule_id=bs.get("rule_id", "LRC-BLIND-SPOT"),
        summary=bs.get("summary", f"Blind spot at {file_path}:{line}"),
        evidence=[f"{file_path}:{line}"], confirmed_by="rule", envelope_status="open",
    )

def _collect_orphan_decisions(decisions: list[dict], used_ids: set[str], stale: list[dict]) -> None:
    for dec in decisions:
        if dec.get("fact_id", "") not in used_ids:
            stale.append(dec)

def _stale_verdict(dec: dict) -> dict:
    fact_id = dec.get("fact_id", "")
    return make_verdict(
        fact_id=fact_id, key=dec.get("key") or fact_id,
        scope_id=dec.get("scope_id") or "decision_ledger",
        verdict_kind="stale_decision", blocking=True, rule_id="LRC-STALE-DECISION",
        summary=f"Stale or orphan decision for {fact_id}",
        evidence=[fact_id], confirmed_by="rule", envelope_status="open",
    )

def _merge_consumers(consumers: list[dict], runtime_consumers: list[dict] | None) -> list[dict]:
    merged = list(consumers)
    if not runtime_consumers:
        return merged
    seen = {c.get("fact_id", "") for c in merged}
    for rc in runtime_consumers:
        fid = rc.get("fact_id", "")
        if fid not in seen:
            seen.add(fid)
            merged.append(rc)
    return merged

def _collect_verdicts(
    all_consumers: list[dict], providers: list[dict], blind_spots: list[dict],
    exec_graph: dict, decision_map: dict[str, dict], mode: str, strict_test_env: bool,
) -> tuple[list[dict], list[dict], set[str]]:
    verdicts, stale, used_ids = [], [], set()
    has_bs = bool(blind_spots)
    for c in all_consumers:
        v = _eval_consumer(c, providers, exec_graph, mode, strict_test_env)
        if v is not None:
            verdicts.append(_overlay_decision(v, c, decision_map, stale, used_ids))
    for p in providers:
        v = _eval_provider(p, all_consumers, exec_graph, has_bs)
        if v is not None:
            verdicts.append(_overlay_decision(v, p, decision_map, stale, used_ids))
    for bs in blind_spots:
        verdicts.append(_overlay_decision(_eval_blind_spot(bs), bs, decision_map, stale, used_ids))
    return verdicts, stale, used_ids

def _finalize_result(
    verdicts: list[dict], decisions: list[dict], stale: list[dict], used_ids: set[str]
) -> dict:
    _collect_orphan_decisions(decisions, used_ids, stale)
    for dec in stale:
        verdicts.append(_stale_verdict(dec))
    has_blocking = any(v.get("blocking", False) for v in verdicts)
    return {"verdicts": verdicts, "stale_decisions": stale, "has_blocking": has_blocking}

def reconcile_env_graph(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict],
    exec_graph: dict, decisions: list[dict], mode: str = "service",
    strict_test_env: bool = False, runtime_consumers: list[dict] | None = None,
) -> dict:
    if mode not in ALLOWED_MODES:
        raise ValueError(f"Invalid mode: {mode}")
    all_consumers = _merge_consumers(consumers, runtime_consumers)
    decision_map = {d["fact_id"]: d for d in decisions if "fact_id" in d}
    verdicts, stale, used_ids = _collect_verdicts(
        all_consumers, providers, blind_spots, exec_graph, decision_map, mode, strict_test_env
    )
    return _finalize_result(verdicts, decisions, stale, used_ids)
