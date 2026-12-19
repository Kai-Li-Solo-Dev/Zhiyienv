from __future__ import annotations

from zhiyienv.core import rules_core, schema_core  # noqa: F401


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty str")
    return value


def _validate_bundle_envelope(
    bundle: object, policies: object
) -> tuple[str, str, bool, list]:
    if not isinstance(bundle, dict) or not isinstance(policies, dict):
        raise ValueError("bundle and policies must be dicts")
    contract_kind = _require_non_empty_str(bundle.get("contract_kind"), "contract_kind")
    if contract_kind not in policies:
        raise ValueError(f"unknown contract_kind: {contract_kind}")
    source_name = _require_non_empty_str(bundle.get("source_name"), "source_name")
    rtc = bundle.get("residual_taint_checked")
    if not isinstance(rtc, bool):
        raise ValueError("residual_taint_checked must be a bool")
    records = bundle.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    return contract_kind, source_name, rtc, records


def _passthrough_filter(record: object, source_name: str) -> dict | None:
    if record is None:
        return None
    if not isinstance(record, dict):
        raise ValueError(f"passthrough record from {source_name} must be a dict or None")
    if record.get("action") not in ("consumer", "provider", "evidence_only"):
        raise ValueError(f"invalid passthrough action: {record.get('action')!r}")
    return dict(record)


def _resolve_policy_filter(policy: object):
    if not isinstance(policy, dict):
        raise ValueError("policy must be a dict")
    fn = policy.get("filter_ingest_record")
    if callable(fn):
        return fn
    if policy.get("mode") == "identity" or fn == "passthrough":
        return _passthrough_filter
    raise ValueError("policy must define callable filter_ingest_record or passthrough mode")


def _apply_filter_result(
    result: object,
    consumers: list[dict],
    providers: list[dict],
    runtime_evidence: list[dict],
) -> None:
    if not isinstance(result, dict):
        raise ValueError("filter result must be a dict or None")
    action = result.get("action")
    targets = {"consumer": consumers, "provider": providers}
    if action in targets:
        fact = result.get("fact")
        if not isinstance(fact, dict):
            raise ValueError(f"{action} result requires a dict fact")
        targets[action].append(fact)
        if isinstance(result.get("evidence"), dict):
            runtime_evidence.append(result["evidence"])
        return
    if not all((action == "evidence_only", isinstance(result.get("evidence"), dict))):
        raise ValueError(f"invalid filter result for action: {action!r}")
    runtime_evidence.append(result["evidence"])


def receive_ingest_bundle(bundle: dict, policies: dict) -> dict:
    contract_kind, source_name, rtc, records = _validate_bundle_envelope(bundle, policies)
    filter_fn = _resolve_policy_filter(policies[contract_kind])
    consumers: list[dict] = []
    providers: list[dict] = []
    runtime_evidence: list[dict] = []
    for record in records:
        result = filter_fn(record, source_name)
        if result is not None:
            _apply_filter_result(result, consumers, providers, runtime_evidence)
    unchecked = {
        True: [],
        False: [{"item": f"ingest:{source_name}", "reason": "residual_taint_checked=false"}],
    }[rtc]
    return {
        "contract_kind": contract_kind,
        "source_name": source_name,
        "residual_taint_checked": rtc,
        "consumers": consumers,
        "providers": providers,
        "runtime_evidence": runtime_evidence,
        "unchecked": unchecked,
    }


def _validate_batch_list(batches: object, name: str) -> list[dict]:
    if not isinstance(batches, list):
        raise ValueError(f"{name} must be a list")
    for idx, item in enumerate(batches):
        if not isinstance(item, dict):
            raise ValueError(f"{name}[{idx}] must be a dict")
    return list(batches)


def _extend_dedup_facts(
    dest: list[dict], seen: set[str], items: object, field_name: str
) -> None:
    if items is None:
        return
    if not isinstance(items, list):
        raise ValueError(f"{field_name} must be a list")
    for idx, fact in enumerate(items):
        if not isinstance(fact, dict):
            raise ValueError(f"{field_name}[{idx}] must be a dict")
        fid = _require_non_empty_str(fact.get("fact_id"), f"{field_name}[{idx}].fact_id")
        if fid not in seen:
            seen.add(fid)
            dest.append(fact)


def _extend_list_dicts(dest: list[dict], items: object, field_name: str) -> None:
    if items is None:
        return
    if not isinstance(items, list):
        raise ValueError(f"{field_name} must be a list")
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{field_name}[{idx}] must be a dict")
        dest.append(item)


def _merge_batch(
    batch: dict, acc: dict[str, list[dict]], seen: dict[str, set[str]]
) -> None:
    _extend_dedup_facts(acc["consumers"], seen["consumers"], batch.get("consumers"), "consumers")
    _extend_dedup_facts(acc["providers"], seen["providers"], batch.get("providers"), "providers")
    _extend_dedup_facts(acc["blind_spots"], seen["blind_spots"], batch.get("blind_spots"), "blind_spots")
    _extend_list_dicts(acc["runtime_evidence"], batch.get("runtime_evidence"), "runtime_evidence")
    _extend_list_dicts(acc["unchecked"], batch.get("unchecked"), "unchecked")


def merge_intake(static_batches: list[dict], ingest_results: list[dict]) -> dict:
    statics = _validate_batch_list(static_batches, "static_batches")
    ingests = _validate_batch_list(ingest_results, "ingest_results")
    acc: dict[str, list[dict]] = {
        "consumers": [],
        "providers": [],
        "blind_spots": [],
        "runtime_evidence": [],
        "unchecked": [],
    }
    seen: dict[str, set[str]] = {"consumers": set(), "providers": set(), "blind_spots": set()}
    for batch in statics + ingests:
        _merge_batch(batch, acc, seen)
    return acc
