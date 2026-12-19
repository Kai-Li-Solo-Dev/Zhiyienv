"""Fact envelope, text report, and inventory rendering for zhiyienv."""

from __future__ import annotations

from typing import Any

from zhiyienv.core.schema_core import (
    ENVELOPE_SOURCE,
    FACT_ENVELOPE_STATUSES,
    SCHEMA_VERSION,
)


def _clean_non_empty_list(items: list[Any] | tuple[Any, ...] | None) -> list[str]:
    result: list[str] = []
    if items is None:
        return result
    for item in items:
        if item is not None:
            text = str(item).strip()
            if text:
                result.append(text)
    return result


def _normalize_unchecked(unchecked_items: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    if unchecked_items is None:
        return normalized
    for entry in unchecked_items:
        if isinstance(entry, dict):
            item = str(entry.get("item", "")).strip() or "unknown"
            reason = str(entry.get("reason", "")).strip() or "unchecked"
            normalized.append({"item": item, "reason": reason})
    return normalized


def _normalize_evidence(evidence: Any) -> dict[str, Any]:
    if isinstance(evidence, dict):
        return dict(evidence)
    if isinstance(evidence, (list, tuple)):
        return {"items": list(evidence)}
    if evidence is None:
        return {}
    return {"detail": evidence}


def _verdict_to_finding(verdict: dict[str, Any]) -> dict[str, Any]:
    raw_status = str(verdict.get("envelope_status", verdict.get("status", "open"))).strip()
    status = raw_status if raw_status in FACT_ENVELOPE_STATUSES else "open"
    raw_confirmed = str(verdict.get("confirmed_by", "rule")).strip()
    confirmed_by = raw_confirmed if raw_confirmed in {"rule", "unchecked"} else "rule"
    return {
        "logical_id": str(verdict.get("fact_id", verdict.get("logical_id", ""))),
        "summary": str(verdict.get("summary", "")),
        "evidence": _normalize_evidence(verdict.get("evidence")),
        "confirmed_by": confirmed_by,
        "status": status,
    }


def _blind_spot_to_finding(blind_spot: dict[str, Any]) -> dict[str, Any]:
    snippet = blind_spot.get("norm_snippet")
    items = [snippet] if snippet else []
    return {
        "logical_id": str(blind_spot.get("fact_id", blind_spot.get("logical_id", ""))),
        "summary": str(blind_spot.get("detail", blind_spot.get("summary", ""))),
        "evidence": {
            "items": items,
            "file_path": blind_spot.get("file_path", ""),
            "line": blind_spot.get("line", 0),
        },
        "confirmed_by": "unchecked",
        "status": "needs-info",
    }


def _collect_findings(
    verdicts: list[dict[str, Any]],
    blind_spots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for verdict in verdicts:
        if str(verdict.get("verdict_kind", "")).strip() != "aligned":
            finding = _verdict_to_finding(verdict)
            seen_ids.add(finding["logical_id"])
            findings.append(finding)
    seen_ids.discard("")
    for blind_spot in blind_spots:
        finding = _blind_spot_to_finding(blind_spot)
        if finding["logical_id"] not in seen_ids:
            seen_ids.add(finding["logical_id"])
            seen_ids.discard("")
            findings.append(finding)
    return findings


def build_fact_envelope(
    checked_files: list[Any] | None,
    unchecked_items: list[dict[str, Any]] | None,
    verdicts: list[dict[str, Any]] | None,
    blind_spots: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    return {
        "source": ENVELOPE_SOURCE,
        "schema_version": SCHEMA_VERSION,
        "checked_scope": _clean_non_empty_list(checked_files),
        "unchecked_scope": _normalize_unchecked(unchecked_items),
        "findings": _collect_findings(verdicts or [], blind_spots or []),
    }


def build_error_envelope(error_code: str, message: str, item: str = "cli") -> dict[str, Any]:
    clean_code = (error_code or "").strip()
    clean_msg = (message or "").strip()
    if not clean_code or not clean_msg:
        raise ValueError("error_code and message must be non-empty")
    clean_item = item.strip() or "cli"
    return {
        "source": ENVELOPE_SOURCE,
        "schema_version": SCHEMA_VERSION,
        "checked_scope": [],
        "unchecked_scope": [{"item": clean_item, "reason": f"{clean_code}: {clean_msg}"}],
        "findings": [],
    }


def _resolve_report_status(mode: str, has_blocking: bool) -> str:
    if mode == "inventory":
        return "inventory"
    if has_blocking:
        return "gate_block"
    return "clean"


def _format_finding_lines(findings: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for finding in findings:
        lines.append(
            f"- [{finding['status']}] {finding['logical_id']}: {finding['summary']}"
        )
    return lines


def _format_unchecked_lines(unchecked_scope: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for entry in unchecked_scope:
        lines.append(f"- [unchecked] {entry['item']}: {entry['reason']}")
    return lines


def render_text_report(envelope: dict[str, Any], mode: str, has_blocking: bool) -> str:
    checked = envelope.get("checked_scope", [])
    unchecked = envelope.get("unchecked_scope", [])
    findings = envelope.get("findings", [])
    status = _resolve_report_status(mode, has_blocking)
    lines = [
        f"zhiyienv ({mode}) - status: {status}",
        f"Scope: checked={len(checked)}, unchecked={len(unchecked)}, findings={len(findings)}",
    ]
    lines.extend(_format_finding_lines(findings))
    lines.extend(_format_unchecked_lines(unchecked))
    return "\n".join(lines)


def _collect_inventory_keys(
    consumers: list[dict[str, Any]],
    providers: list[dict[str, Any]],
) -> list[str]:
    keys: set[str] = set()
    for entry in (*consumers, *providers):
        key = str(entry.get("key", "")).strip()
        if key:
            keys.add(key)
    return sorted(keys)


def _collect_inventory_scopes(
    consumers: list[dict[str, Any]],
    providers: list[dict[str, Any]],
    launch_edges: list[dict[str, Any]],
    blind_spots: list[dict[str, Any]],
) -> list[str]:
    scopes: set[str] = set()
    for entry in (*consumers, *providers, *blind_spots):
        scope = str(entry.get("scope_id", "")).strip()
        if scope:
            scopes.add(scope)
    for edge in launch_edges:
        for field in ("scope_id", "source_scope", "target_ref"):
            val = str(edge.get(field, "")).strip()
            if val:
                scopes.add(val)
    return sorted(scopes)


def render_inventory(
    consumers: list[dict[str, Any]],
    providers: list[dict[str, Any]],
    launch_edges: list[dict[str, Any]],
    blind_spots: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "mode": "inventory",
        "blocking": False,
        "counts": {
            "consumers": len(consumers),
            "providers": len(providers),
            "launch_edges": len(launch_edges),
            "blind_spots": len(blind_spots),
        },
        "keys": _collect_inventory_keys(consumers, providers),
        "scopes": _collect_inventory_scopes(consumers, providers, launch_edges, blind_spots),
        "consumers": list(consumers),
        "providers": list(providers),
        "launch_edges": list(launch_edges),
        "blind_spots": list(blind_spots),
    }
