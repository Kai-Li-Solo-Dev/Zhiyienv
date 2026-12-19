from __future__ import annotations

from zhiyienv.core import schema_core

_EXIT_CODE_TO_STATUS: dict[int, str] = {
    schema_core.EXIT_OK: "clean",
    schema_core.EXIT_GATE_BLOCK: "gate_block",
    schema_core.EXIT_USAGE_ERROR: "usage_or_contract_error",
    schema_core.EXIT_SYSTEM_ERROR: "system_error",
}
_COUNT_KEYS: tuple[str, ...] = (
    "blocking_drift",
    "unresolved_blind_spots",
    "stale_decisions",
    "decided",
    "advisory",
    "aligned",
)
_VERDICT_KIND_TO_BUCKET: dict[str, str] = {
    "stale_decision": "stale_decisions",
    "stale_decisions": "stale_decisions",
    "decided": "decided",
    "aligned": "aligned",
    "blind_spot": "unresolved_blind_spots",
    "unresolved_blind_spots": "unresolved_blind_spots",
    "blocking_drift": "blocking_drift",
}


def _verdict_to_finding(verdict: object, idx: int) -> dict:
    if not isinstance(verdict, dict):
        raise ValueError(f"verdicts[{idx}] must be a dict")
    for req in ("fact_id", "summary", "confirmed_by"):
        if req not in verdict:
            raise ValueError(f"verdicts[{idx}] missing {req!r}")
    evidence = verdict.get("evidence")
    if not isinstance(evidence, list):
        raise ValueError(f"verdicts[{idx}].evidence must be a list")
    status = verdict.get("envelope_status")
    if status not in schema_core.FACT_ENVELOPE_STATUSES:
        raise ValueError(f"verdicts[{idx}].envelope_status invalid: {status!r}")
    return {
        "logical_id": verdict["fact_id"],
        "summary": verdict["summary"],
        "evidence": {"items": list(evidence)},
        "confirmed_by": verdict["confirmed_by"],
        "status": status,
    }


def _resolve_exit_status(exit_code: object) -> str:
    if isinstance(exit_code, bool) or not isinstance(exit_code, int):
        raise ValueError("exit_code must be an int")
    if exit_code not in _EXIT_CODE_TO_STATUS:
        raise ValueError(f"unsupported exit_code: {exit_code!r}")
    return _EXIT_CODE_TO_STATUS[exit_code]


def _classify_verdict_bucket(v: dict) -> str:
    bucket = _VERDICT_KIND_TO_BUCKET.get(v.get("verdict_kind"))
    if bucket == "stale_decisions":
        return bucket
    if v.get("decision") is not None:
        return "decided"
    if bucket in ("decided", "aligned", "unresolved_blind_spots"):
        return bucket
    if v.get("blocking") is True:
        return "blocking_drift"
    return bucket or "advisory"


def _count_verdicts(verdicts: list[dict]) -> dict[str, int]:
    counts = {key: 0 for key in _COUNT_KEYS}
    for idx, verdict in enumerate(verdicts):
        if not isinstance(verdict, dict):
            raise ValueError(f"verdicts[{idx}] must be a dict")
        counts[_classify_verdict_bucket(verdict)] += 1
    return counts


def _format_header(command: str, exit_code: int, total: int) -> str:
    if command == "inventory":
        return f"zhiyienv inventory (total: {total})"
    exit_status = _EXIT_CODE_TO_STATUS[exit_code]
    return f"zhiyienv {command} (exit {exit_code}: {exit_status})"


def _format_coverage(coverage: dict) -> str:
    if not coverage:
        return "Coverage: none"
    parts = [
        f"{k}={len(coverage[k])}" if isinstance(coverage[k], list) else f"{k}={coverage[k]}"
        for k in sorted(coverage.keys())
    ]
    return "Coverage: " + ", ".join(parts)


def _format_finding_lines(verdicts: list[dict]) -> list[str]:
    items = [v for v in verdicts if v.get("verdict_kind", "unknown") != "aligned"]
    if not items:
        return ["Findings: none"]
    lines = ["Findings:"]
    for v in items:
        vk = v.get("verdict_kind", "unknown")
        ck = v.get("contract_kind", "unknown")
        fid = v.get("fact_id", "unknown")
        lines.append(f"- [{vk}] [{ck}:{fid}] {v.get('summary', '')}")
    return lines


def verdicts_to_findings(verdicts: list[dict]) -> list[dict]:
    if not isinstance(verdicts, list):
        raise ValueError("verdicts must be a list")
    findings: list[dict] = []
    for idx, verdict in enumerate(verdicts):
        if isinstance(verdict, dict) and verdict.get("verdict_kind") == "aligned":
            continue
        findings.append(_verdict_to_finding(verdict, idx))
    return findings


def render_fact_envelope(
    verdicts: list[dict],
    packs: dict,
    coverage: dict,
    checked_scope: list[str],
    unchecked_scope: list[dict[str, str]],
    exit_code: int,
) -> dict:
    exit_status = _resolve_exit_status(exit_code)
    findings = verdicts_to_findings(verdicts)
    return schema_core.make_fact_envelope(
        checked_scope=checked_scope,
        unchecked_scope=unchecked_scope,
        findings=findings,
        exit_status=exit_status,
        packs=packs,
        verdicts=verdicts,
        coverage=coverage,
    )


def render_error_envelope(
    exit_code: int,
    error_message: str,
    checked_scope: list[str] | None = None,
) -> dict:
    if isinstance(exit_code, bool) or exit_code not in (
        schema_core.EXIT_USAGE_ERROR,
        schema_core.EXIT_SYSTEM_ERROR,
    ):
        raise ValueError("exit_code must be 2 or 3 for error envelope")
    if not isinstance(error_message, str) or not error_message.strip():
        raise ValueError("error_message must be a non-empty str")
    scope = [] if checked_scope is None else checked_scope
    return schema_core.make_fact_envelope(
        checked_scope=scope,
        unchecked_scope=[{"item": schema_core.ENVELOPE_SOURCE, "reason": error_message}],
        findings=[],
        exit_status=_EXIT_CODE_TO_STATUS[exit_code],
        packs={},
        verdicts=[],
        coverage={},
    )


def render_text_report(
    verdicts: list[dict],
    coverage: dict,
    exit_code: int,
    command: str = "check",
) -> str:
    if not isinstance(verdicts, list) or not isinstance(coverage, dict):
        raise ValueError("verdicts must be a list and coverage must be a dict")
    _resolve_exit_status(exit_code)
    if not isinstance(command, str) or not command.strip():
        raise ValueError("command must be a non-empty str")
    counts = _count_verdicts(verdicts)
    summary_parts = ", ".join(f"{k}={counts[k]}" for k in _COUNT_KEYS)
    lines = [
        _format_header(command, exit_code, len(verdicts)),
        f"Summary: total={len(verdicts)}, {summary_parts}",
        _format_coverage(coverage),
        *_format_finding_lines(verdicts),
    ]
    return "\n".join(lines) + "\n"
