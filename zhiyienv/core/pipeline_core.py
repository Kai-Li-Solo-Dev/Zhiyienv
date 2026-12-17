from __future__ import annotations

from zhiyienv.core import (
    domain_types_core,
    intake_receiver_core,
    reconcile_core,
    report_render_core,
    rules_core,
    schema_core,
)

_COVERAGE_BUCKETS: tuple[str, ...] = (
    "scanned",
    "excluded_dirs_files",
    "unsupported",
    "parse_error",
    "unreadable",
)
_UNCHECKED_BUCKETS: tuple[str, ...] = (
    "unsupported",
    "parse_error",
    "unreadable",
)


def _validate_pipeline_args(
    file_records: object, coverage: object, decisions: object,
    ingest_bundles: object, extractors: object, policies: object,
    mode: object, command: object,
) -> None:
    for name, val in (
        ("file_records", file_records), ("decisions", decisions),
        ("ingest_bundles", ingest_bundles), ("extractors", extractors),
    ):
        if not isinstance(val, list):
            raise ValueError(f"{name} must be a list of dicts")
        if not all(map(lambda x: isinstance(x, dict), val)):
            raise ValueError(f"{name} must be a list of dicts")
    if not all((
        isinstance(coverage, dict), isinstance(policies, dict),
        isinstance(mode, str), bool(str(mode).strip()),
        command in ("check", "inventory"),
    )):
        raise ValueError("invalid coverage, policies, mode, or command")


def _build_contract_validators(policies: dict) -> dict:
    validators: dict = {}
    for kind, policy in policies.items():
        fn = policy.get("validate_config") if isinstance(policy, dict) else None
        validators[kind] = fn if callable(fn) else dict
    return validators


def _init_coverage_copy(coverage: dict) -> dict:
    cov = dict(coverage)
    for bucket in _COVERAGE_BUCKETS:
        if isinstance(cov.get(bucket), list):
            cov[bucket] = list(cov[bucket])
        elif bucket not in cov:
            cov[bucket] = []
    return cov


def _move_to_parse_error(cov: dict, path: str) -> None:
    for bucket in _COVERAGE_BUCKETS:
        items = cov.get(bucket)
        if isinstance(items, list):
            cov[bucket] = [p for p in items if p != path]
    err_bucket = cov.setdefault("parse_error", [])
    if path not in err_bucket:
        err_bucket.append(path)


def _match_extractor(ext: dict, path: str) -> bool:
    name = ext.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("extractor missing non-empty 'name'")
    match_fn = ext.get("match")
    if callable(match_fn):
        return bool(match_fn(path))
    suffix = ext.get("match_suffix")
    if isinstance(suffix, str):
        return path.endswith(suffix)
    raise ValueError(f"extractor {name!r} missing match or match_suffix")


def _run_single_extractor(
    ext: dict, path: str, content: str, contracts_cfg: dict
) -> dict:
    extract_fn = ext.get("extract")
    if callable(extract_fn):
        res = extract_fn(path, content, contracts_cfg)
        if not isinstance(res, dict):
            raise ValueError(f"extractor {ext.get('name')!r} must return a dict")
        return res
    static_res = ext.get("static_result")
    if isinstance(static_res, dict):
        return dict(static_res)
    raise ValueError(f"extractor {ext.get('name')!r} missing extract or static_result")


def _run_extractors(
    file_records: list[dict],
    extractors: list[dict],
    contracts_cfg: dict,
    cov: dict,
) -> list[dict]:
    batches: list[dict] = []
    for rec in file_records:
        path = rec.get("path", "")
        content = rec.get("content", "")
        for ext in extractors:
            if not _match_extractor(ext, path):
                continue
            res = _run_single_extractor(ext, path, content, contracts_cfg)
            batches.append(res)
            if res.get("parse_error"):
                _move_to_parse_error(cov, path)
    return batches


def _ingest_all(ingest_bundles: list[dict], policies: dict) -> list[dict]:
    return [
        intake_receiver_core.receive_ingest_bundle(bundle, policies)
        for bundle in ingest_bundles
    ]


def _cov_entry_to_unchecked(entry: object, bucket: str) -> dict[str, str]:
    if not isinstance(entry, dict):
        return {"item": str(entry), "reason": bucket}
    reason = entry.get("reason") or entry.get("rule") or bucket
    return {"item": str(entry["path"]), "reason": str(reason)}


def _build_unchecked_scope(merged_unchecked: list[dict], cov: dict) -> list[dict[str, str]]:
    scope: list[dict[str, str]] = []
    for u in merged_unchecked:
        label = u.get("item", u.get("path", "unchecked"))
        scope.append({"item": str(label), "reason": str(u.get("reason") or "unchecked")})
    for bucket in _UNCHECKED_BUCKETS:
        for entry in cov.get(bucket, []):
            scope.append(_cov_entry_to_unchecked(entry, bucket))
    return scope


def _make_error_result(
    exit_code: int, error_message: str, cov: dict, command: str
) -> dict:
    checked_scope = list(cov["scanned"]) if isinstance(cov.get("scanned"), list) else []
    envelope = report_render_core.render_error_envelope(
        exit_code, error_message, checked_scope
    )
    text = report_render_core.render_text_report([], cov, exit_code, command)
    return {"exit_code": exit_code, "envelope": envelope, "text": text, "catalog": None}


def _finalize_success(
    merged: dict, rec_res: dict, cov: dict, command: str
) -> dict:
    domain_types = domain_types_core.materialize_domain_types(
        merged["consumers"],
        merged["providers"],
        rec_res["blind_spots"],
        cov,
        schema_core.ENVELOPE_SOURCE,
        merged["unchecked"],
    )
    catalog = {"schema_version": schema_core.SCHEMA_VERSION, "types": domain_types}
    packs = {dt: entry["pack"] for dt, entry in domain_types.items()}
    checked_scope = list(cov.get("scanned", []))
    unchecked_scope = _build_unchecked_scope(merged["unchecked"], cov)
    exit_code = schema_core.EXIT_OK if command == "inventory" else rec_res["exit_code"]
    envelope = report_render_core.render_fact_envelope(
        rec_res["verdicts"], packs, cov, checked_scope, unchecked_scope, exit_code
    )
    text = report_render_core.render_text_report(
        rec_res["verdicts"], cov, exit_code, command
    )
    return {"exit_code": exit_code, "envelope": envelope, "text": text, "catalog": catalog}


def run_check_pipeline(
    file_records: list[dict], coverage: dict, raw_config: dict,
    decisions: list[dict], ingest_bundles: list[dict], extractors: list[dict],
    policies: dict, mode: str = "service", command: str = "check",
) -> dict:
    _validate_pipeline_args(file_records, coverage, decisions, ingest_bundles,
                            extractors, policies, mode, command)
    cov = _init_coverage_copy(coverage)
    try:
        config = rules_core.validate_config(raw_config, _build_contract_validators(policies))
    except ValueError as exc:
        return _make_error_result(schema_core.EXIT_USAGE_ERROR, str(exc), cov, command)
    static_batches = _run_extractors(file_records, extractors, config["contracts"], cov)
    try:
        ingest_results = _ingest_all(ingest_bundles, policies)
    except ValueError as exc:
        return _make_error_result(schema_core.EXIT_USAGE_ERROR, str(exc), cov, command)
    merged = intake_receiver_core.merge_intake(static_batches, ingest_results)
    rec_res = reconcile_core.reconcile_contracts(
        merged["consumers"], merged["providers"], merged["blind_spots"],
        merged["runtime_evidence"], cov, decisions, policies, mode, config["contracts"],
    )
    if not rec_res["ok"]:
        return _make_error_result(rec_res["exit_code"], rec_res["error"], cov, command)
    return _finalize_success(merged, rec_res, cov, command)
