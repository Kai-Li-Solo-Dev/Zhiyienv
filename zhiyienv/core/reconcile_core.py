from __future__ import annotations

from zhiyienv.core import coverage_gate_core, decision_ledger_core, schema_core


def _validate_reconcile_inputs(
    consumers: object,
    providers: object,
    blind_spots: object,
    runtime_evidence: object,
    coverage: object,
    decisions: object,
    policies: object,
    mode: object,
    contract_configs: object,
) -> None:
    list_args = (
        ("consumers", consumers), ("providers", providers), ("blind_spots", blind_spots),
        ("runtime_evidence", runtime_evidence), ("decisions", decisions),
    )
    for name, val in list_args:
        if not isinstance(val, list) or not all(isinstance(x, dict) for x in val):
            raise ValueError(f"{name} must be a list of dicts")
    if not all((isinstance(coverage, dict), isinstance(policies, dict),
                isinstance(mode, str), mode, isinstance(contract_configs, (dict, type(None))))):
        raise ValueError("invalid coverage, policies, mode, or contract_configs")


def _collect_allowed_statuses(policies: dict) -> set[str]:
    allowed: set[str] = set()
    for policy in policies.values():
        if isinstance(policy, dict):
            statuses = policy.get("allowed_decision_statuses") or ()
            allowed.update(statuses)
    return allowed


def _verify_ledger(decisions: list[dict], policies: dict, cov_check: dict) -> dict:
    allowed = _collect_allowed_statuses(policies)
    if not allowed and not decisions:
        return {"ok": True, "by_fact_id": {}}
    if not allowed:
        return {
            "ok": False, "exit_code": schema_core.EXIT_SYSTEM_ERROR,
            "error": "corrupted_decision_ledger",
            "details": ["no allowed_decision_statuses configured"],
            "coverage_check": cov_check,
        }
    res = decision_ledger_core.verify_ledger_entries(decisions, allowed)
    if not res["ok"]:
        return {
            "ok": False, "exit_code": res["exit_code"], "error": res["error"],
            "details": res["details"], "coverage_check": cov_check,
        }
    return {"ok": True, "by_fact_id": res["by_fact_id"]}


def _collect_contract_kinds(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict], policies: dict
) -> list[str]:
    kinds: set[str] = set(policies.keys())
    for items in (consumers, providers, blind_spots):
        for item in items:
            ck = item.get("contract_kind")
            if isinstance(ck, str) and ck:
                kinds.add(ck)
    return sorted(kinds)


def _make_blind_spot_verdict(bs: dict) -> dict:
    return schema_core.make_verdict(
        fact_id=bs["fact_id"],
        contract_kind=bs["contract_kind"],
        key=bs.get("detail") or bs["rule_id"],
        boundary=bs["boundary"],
        verdict_kind="blind_spot",
        blocking=True,
        rule_id=bs["rule_id"],
        summary=f"Unresolved blind spot ({bs['rule_id']}): {bs['detail']}",
        evidence=[f"{bs['file']}:{bs['line']}"],
        confirmed_by="unchecked",
        envelope_status="needs-info",
    )


def _run_kind_policy(
    contract_kind: str, consumers: list[dict], providers: list[dict],
    blind_spots: list[dict], runtime_evidence: list[dict],
    policies: dict, mode: str, contract_configs: dict | None,
) -> tuple[list[dict], list[dict]]:
    policy = policies.get(contract_kind)
    if not isinstance(policy, dict):
        raise ValueError(f"missing policy for contract_kind: {contract_kind}")
    kind_c = list(filter(lambda x: x.get("contract_kind") == contract_kind, consumers))
    kind_p = list(filter(lambda x: x.get("contract_kind") == contract_kind, providers))
    kind_bs = list(filter(lambda x: x.get("contract_kind") == contract_kind, blind_spots))
    attach_fn = policy.get("attach_runtime_evidence")
    attached_bs = list(attach_fn(kind_bs, runtime_evidence)) if callable(attach_fn) else kind_bs
    kind_cfg = contract_configs.get(contract_kind, {}) if contract_configs else {}
    classify_fn = policy.get("classify_verdicts")
    if callable(classify_fn):
        raw_verdicts = list(classify_fn(kind_c, kind_p, attached_bs, mode, kind_cfg))
    elif "static_verdicts" in policy:
        raw_verdicts = list(map(dict, policy["static_verdicts"]))
    else:
        raise ValueError(f"policy for {contract_kind} missing classify_verdicts")
    bs_verdicts = list(map(_make_blind_spot_verdict, attached_bs))
    return raw_verdicts + bs_verdicts, attached_bs


def _collect_expr_hashes(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict]
) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for items in (consumers, providers, blind_spots):
        for item in items:
            hashes[item["fact_id"]] = item["expr_hash"]
    return hashes


def _apply_active_decision(verdict: dict, active_decisions: dict[str, dict]) -> dict:
    out = dict(verdict)
    dec = active_decisions.get(out["fact_id"])
    if dec is None:
        return out
    out["blocking"] = False
    out["envelope_status"] = "rejected" if dec["status"] == "ignored_optional" else "confirmed"
    out["decision"] = dict(dec)
    return out


def _make_stale_decision_verdict(sd: dict) -> dict:
    dec = sd["decision"]
    return schema_core.make_verdict(
        fact_id=sd["fact_id"],
        contract_kind="decision_ledger",
        key=sd["fact_id"],
        boundary="decision_ledger",
        verdict_kind="stale_decision",
        blocking=True,
        rule_id=sd["stale_reason"],
        summary=f"Stale decision for {sd['fact_id']}: {sd['stale_reason']}",
        evidence=[f"decision_fp:{dec['decision_fp']}"],
        confirmed_by="rule",
        envelope_status="open",
        decision=dec,
    )


def _dedupe_verdicts(verdicts: list[dict], stale_verdicts: list[dict]) -> list[dict]:
    by_id: dict[str, dict] = {}
    for v in verdicts:
        by_id.setdefault(v["fact_id"], v)
    for sv in stale_verdicts:
        fid = sv["fact_id"]
        if fid not in by_id or not by_id[fid]["blocking"]:
            by_id[fid] = sv
    return list(by_id.values())


def reconcile_contracts(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict],
    runtime_evidence: list[dict], coverage: dict, decisions: list[dict],
    policies: dict, mode: str = "service", contract_configs: dict | None = None,
) -> dict:
    _validate_reconcile_inputs(consumers, providers, blind_spots, runtime_evidence, coverage, decisions, policies, mode, contract_configs)
    cov_check = coverage_gate_core.verify_coverage(coverage)
    if not cov_check["ok"]:
        return {"ok": False, "exit_code": cov_check["exit_code"], "error": cov_check["error"], "coverage_check": cov_check}
    ledger = _verify_ledger(decisions, policies, cov_check)
    if not ledger["ok"]:
        return ledger
    raw_verdicts, attached_all_bs = [], []
    for kind in _collect_contract_kinds(consumers, providers, blind_spots, policies):
        kv, kbs = _run_kind_policy(kind, consumers, providers, blind_spots, runtime_evidence, policies, mode, contract_configs)
        raw_verdicts.extend(kv)
        attached_all_bs.extend(kbs)
    rec = decision_ledger_core.reconcile_decisions(ledger["by_fact_id"], _collect_expr_hashes(consumers, providers, attached_all_bs))
    overlaid = list(map(lambda v: _apply_active_decision(v, rec["active"]), raw_verdicts))
    stale_v = list(map(_make_stale_decision_verdict, rec["stale_decisions"]))
    verdicts = _dedupe_verdicts(overlaid, stale_v)
    exit_code = {True: schema_core.EXIT_GATE_BLOCK, False: schema_core.EXIT_OK}[any(map(lambda v: v["blocking"], verdicts))]
    return {"ok": True, "exit_code": exit_code, "verdicts": verdicts, "blind_spots": attached_all_bs, "stale_decisions": rec["stale_decisions"], "coverage_check": cov_check}
