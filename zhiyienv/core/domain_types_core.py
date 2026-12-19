from __future__ import annotations

import json

from zhiyienv.core import schema_core


def _require_dict_list(items: object, name: str) -> list[dict]:
    if not isinstance(items, list):
        raise ValueError(f"{name} must be a list")
    out: list[dict] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{name}[{idx}] must be a dict")
        out.append(dict(item))
    return out


def _pack_bytes(pack: dict) -> int:
    encoded = json.dumps(
        pack, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return len(encoded)


def _clone_pack(pack: dict) -> dict:
    cloned: dict = {}
    for key, val in pack.items():
        if isinstance(val, list):
            cloned[key] = list(val)
            continue
        if isinstance(val, dict):
            copy_val = dict(val)
            if isinstance(copy_val.get("items"), list):
                copy_val["items"] = list(copy_val["items"])
            cloned[key] = copy_val
            continue
        cloned[key] = val
    return cloned


def _cap_pack_lists(cloned: dict) -> None:
    limit = schema_core.MAX_PACK_LIST_ITEMS
    for key, val in cloned.items():
        if isinstance(val, list):
            cloned[key] = val[:limit]
            continue
        if not isinstance(val, dict):
            continue
        items = val.get("items")
        if isinstance(items, list):
            val["items"] = items[:limit]
            val["shown"] = len(val["items"])


def _find_longest_shrinkable(cloned: dict) -> str | None:
    best_key: str | None = None
    best_len = 0
    for key in sorted(cloned.keys()):
        val = cloned[key]
        if isinstance(val, list):
            cur_len = len(val)
        elif isinstance(val, dict) and isinstance(val.get("items"), list):
            cur_len = len(val["items"])
        else:
            cur_len = 0
        if cur_len > best_len:
            best_key = key
            best_len = cur_len
    return best_key


def _shrink_pack_once(cloned: dict, target: str) -> None:
    val = cloned[target]
    if isinstance(val, list):
        val.pop()
        return
    if isinstance(val, dict) and isinstance(val.get("items"), list):
        val["items"].pop()
        val["shown"] = len(val["items"])


def _fact_sort_key(item: dict) -> tuple[str, int, str]:
    raw_line = item.get("line", 0)
    line = raw_line if type(raw_line) is int else 0
    return (str(item.get("file", "")), line, str(item.get("fact_id", "")))


def _count_by_field(items: list[dict], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(item.get(field, "unknown"))
        counts[key] = counts.get(key, 0) + 1
    return {k: counts[k] for k in sorted(counts)}


def _make_preview_items(items: list[dict], id_field: str) -> list[dict]:
    previews: list[dict] = []
    for item in items:
        raw_line = item.get("line", 0)
        line = raw_line if type(raw_line) is int else 0
        previews.append({
            "fact_id": str(item.get("fact_id", "")),
            id_field: str(item.get(id_field, "")),
            "boundary": str(item.get("boundary", "")),
            "file": str(item.get("file", "")),
            "line": line,
        })
    return previews


def _build_fact_pack(
    items: list[dict], second_count_field: str, preview_id_field: str
) -> dict:
    pack = {
        "total": len(items),
        "by_boundary": _count_by_field(items, "boundary"),
        f"by_{second_count_field}": _count_by_field(items, second_count_field),
        "preview": build_bounded_list(_make_preview_items(items, preview_id_field)),
    }
    return compact_pack_to_budget(pack)


def _build_coverage_pack(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict],
    unchecked: list[dict], coverage: dict,
) -> dict:
    raw_total = coverage.get("total")
    total = raw_total if type(raw_total) is int and raw_total >= 0 else len(consumers) + len(providers) + len(blind_spots)
    raw_bb = coverage.get("by_boundary")
    if isinstance(raw_bb, dict):
        by_boundary = {str(k): int(raw_bb[k]) for k in sorted(raw_bb)}
    else:
        by_boundary = _count_by_field(consumers + providers + blind_spots, "boundary")
    details = dict(filter(lambda kv: isinstance(kv[1], (str, int, float, bool)), sorted(coverage.items())))
    details.pop("total", None)
    details.pop("by_boundary", None)
    return compact_pack_to_budget({
        "total": total, "consumers_total": len(consumers),
        "providers_total": len(providers), "blind_spots_total": len(blind_spots),
        "unchecked_total": len(unchecked), "by_boundary": by_boundary, "details": details,
    })


def build_bounded_list(
    items: list, limit: int = schema_core.MAX_PACK_LIST_ITEMS
) -> dict:
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    if type(limit) is not int or not (1 <= limit <= schema_core.MAX_PACK_LIST_ITEMS):
        raise ValueError(f"limit must be an int in [1, {schema_core.MAX_PACK_LIST_ITEMS}]")
    shown_items = items[:limit]
    return {"items": shown_items, "shown": len(shown_items), "total": len(items)}


def compact_pack_to_budget(pack: dict) -> dict:
    if not isinstance(pack, dict):
        raise ValueError("pack must be a dict")
    cloned = _clone_pack(pack)
    _cap_pack_lists(cloned)
    while _pack_bytes(cloned) > schema_core.MAX_PACK_BYTES:
        target = _find_longest_shrinkable(cloned)
        if target is None:
            raise ValueError("pack cannot fit within MAX_PACK_BYTES")
        _shrink_pack_once(cloned, target)
    schema_core.validate_pack_budget(cloned)
    return cloned


def materialize_domain_types(
    consumers: list[dict], providers: list[dict], blind_spots: list[dict],
    coverage: dict, provider_name: str = "zhiyienv", unchecked: list[dict] | None = None,
) -> dict:
    sc = sorted(_require_dict_list(consumers, "consumers"), key=_fact_sort_key)
    sp = sorted(_require_dict_list(providers, "providers"), key=_fact_sort_key)
    sb = sorted(_require_dict_list(blind_spots, "blind_spots"), key=_fact_sort_key)
    if not isinstance(coverage, dict):
        raise ValueError("coverage must be a dict")
    if not isinstance(provider_name, str) or not provider_name:
        raise ValueError("provider_name must be a non-empty str")
    unch = [] if unchecked is None else _require_dict_list(unchecked, "unchecked")
    status = ("ok", "partial")[bool(unch)]
    return {
        "boundary_consumers": schema_core.make_domain_envelope(
            "boundary_consumers", status, provider_name, unch, _build_fact_pack(sc, "contract_kind", "key"), sc),
        "boundary_providers": schema_core.make_domain_envelope(
            "boundary_providers", status, provider_name, unch, _build_fact_pack(sp, "contract_kind", "key"), sp),
        "boundary_blind_spots": schema_core.make_domain_envelope(
            "boundary_blind_spots", status, provider_name, unch, _build_fact_pack(sb, "rule_id", "rule_id"), sb),
        "boundary_coverage": schema_core.make_domain_envelope(
            "boundary_coverage", status, provider_name, unch, _build_coverage_pack(sc, sp, sb, unch, coverage), [dict(coverage)] * bool(coverage)),
    }
