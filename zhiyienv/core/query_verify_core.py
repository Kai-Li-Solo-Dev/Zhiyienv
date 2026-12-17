from __future__ import annotations

import fnmatch
import re

from zhiyienv.core import schema_core

_VALID_FILTER_KEYS: frozenset[str] = frozenset(
    {"contract_kind", "boundary", "status", "file", "key"}
)
_GLOB_FILTER_KEYS: frozenset[str] = frozenset({"file", "key"})
_SEARCH_FIELDS: tuple[str, ...] = (
    "key",
    "file",
    "fact_id",
    "enclosing_qualname",
    "detail",
    "norm_snippet",
)
_CITATION_RE: re.Pattern[str] = re.compile(
    r"\[([a-z_]+):([0-9a-f]{12}(?:#[0-9]+)?)\]"
)


def _validate_catalog(catalog: object) -> dict:
    if not isinstance(catalog, dict) or not isinstance(catalog.get("types"), dict):
        raise ValueError("catalog must be a dict with 'types' dict")
    return catalog


def _validate_filter_key(key: object, idx: int) -> str:
    if not isinstance(key, str) or key not in _VALID_FILTER_KEYS:
        raise ValueError(f"filters[{idx}] invalid filter key: {key!r}")
    return key


def _validate_filter_pair(item: object, idx: int) -> tuple[str, str]:
    if not isinstance(item, (list, tuple)) or len(item) != 2:
        raise ValueError(f"filters[{idx}] must be a 2-element pair")
    key = _validate_filter_key(item[0], idx)
    val = item[1]
    if not isinstance(val, str) or not val:
        raise ValueError(f"filters[{idx}] value must be a non-empty str")
    return key, val


def _matches_filter(fact: dict, field: str, pattern: str) -> bool:
    raw = fact.get(field)
    if not isinstance(raw, str):
        return False
    if field in _GLOB_FILTER_KEYS:
        return fnmatch.fnmatchcase(raw, pattern)
    return raw == pattern


def _fact_matches_all(fact: dict, pairs: list[tuple[str, str]]) -> bool:
    for field, pattern in pairs:
        if not _matches_filter(fact, field, pattern):
            return False
    return True


def _summarize_pack_entry(domain_type: str, entry: object) -> dict:
    if not isinstance(entry, dict) or not isinstance(entry.get("facts"), list):
        raise ValueError(
            f"catalog.types[{domain_type!r}] must be a dict with 'facts' list"
        )
    return {
        "type": entry.get("type", domain_type),
        "status": entry.get("status"),
        "provider": entry.get("provider"),
        "unchecked": entry.get("unchecked"),
        "pack": entry.get("pack"),
        "fact_count": len(entry["facts"]),
    }


def _fact_matches_query(fact: object, needle: str) -> bool:
    if not isinstance(fact, dict):
        return False
    for field in _SEARCH_FIELDS:
        val = fact.get(field)
        if isinstance(val, str) and needle in val.lower():
            return True
    return False


def _fact_ids_from_entry(entry: object) -> set[str] | None:
    if not isinstance(entry, dict) or not isinstance(entry.get("facts"), list):
        return None
    out: set[str] = set()
    for fact in entry["facts"]:
        if isinstance(fact, dict) and isinstance(fact.get("fact_id"), str):
            out.add(fact["fact_id"])
    return out


def _build_fact_id_index(types_map: dict) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for domain_type, entry in types_map.items():
        ids = _fact_ids_from_entry(entry)
        if ids is not None:
            index[domain_type] = ids
    return index


def parse_filters(raw_filters: list[str]) -> list[list[str]]:
    if not isinstance(raw_filters, list):
        raise ValueError("raw_filters must be a list")
    parsed: list[list[str]] = []
    for idx, item in enumerate(raw_filters):
        if not isinstance(item, str) or "=" not in item:
            raise ValueError(f"raw_filters[{idx}] must be a 'key=value' str")
        key, val = item.split("=", 1)
        k, v = _validate_filter_pair((key, val), idx)
        parsed.append([k, v])
    return parsed


def _parse_filter_pairs(filters: list[list[str] | tuple[str, str]]) -> list[tuple[str, str]]:
    return [_validate_filter_pair(item, idx) for idx, item in enumerate(filters)]


def filter_facts(
    facts: list[dict], filters: list[list[str] | tuple[str, str]]
) -> list[dict]:
    if not isinstance(facts, list) or not isinstance(filters, list):
        raise ValueError("facts and filters must be lists")
    pairs = _parse_filter_pairs(filters)
    out: list[dict] = []
    for idx, fact in enumerate(facts):
        if not isinstance(fact, dict):
            raise ValueError(f"facts[{idx}] must be a dict")
        if _fact_matches_all(fact, pairs):
            out.append(fact)
    return out


def query_packs(catalog: dict) -> dict:
    cat = _validate_catalog(catalog)
    return {
        domain_type: _summarize_pack_entry(domain_type, entry)
        for domain_type, entry in cat["types"].items()
    }


def query_get(
    catalog: dict,
    domain_type: str,
    filters: list[list[str] | tuple[str, str]] | None = None,
) -> dict:
    cat = _validate_catalog(catalog)
    types_map = cat["types"]
    if not isinstance(domain_type, str) or domain_type not in types_map:
        raise ValueError(
            f"unknown domain_type {domain_type!r}; available: {sorted(types_map.keys())}"
        )
    entry = types_map[domain_type]
    if not isinstance(entry, dict) or not isinstance(entry.get("facts"), list):
        raise ValueError(
            f"catalog.types[{domain_type!r}] must be a dict with 'facts' list"
        )
    filtered = filter_facts(entry["facts"], [] if filters is None else filters)
    return {"type": domain_type, "facts": filtered, "total": len(filtered)}


def _collect_query_matches(types_map: dict, needle: str) -> list[dict]:
    matched: list[dict] = []
    for entry in types_map.values():
        if not isinstance(entry, dict) or not isinstance(entry.get("facts"), list):
            continue
        for fact in entry["facts"]:
            if _fact_matches_query(fact, needle):
                matched.append(fact)
    return matched


def query_search(
    catalog: dict,
    query: str,
    filters: list[list[str] | tuple[str, str]] | None = None,
) -> list[dict]:
    cat = _validate_catalog(catalog)
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty str")
    matched = _collect_query_matches(cat["types"], query.lower())
    return filter_facts(matched, [] if filters is None else filters)


def verify_report_citations(catalog: dict, report_text: str) -> dict:
    cat = _validate_catalog(catalog)
    if not isinstance(report_text, str):
        raise ValueError("report_text must be a str")
    index = _build_fact_id_index(cat["types"])
    valid: list[dict] = []
    invalid: list[dict] = []
    for domain_type, fact_id in _CITATION_RE.findall(report_text):
        item = {"token": f"[{domain_type}:{fact_id}]", "type": domain_type, "fact_id": fact_id}
        if fact_id in index.get(domain_type, set()):
            valid.append(item)
        else:
            invalid.append(item)
    ok = len(invalid) == 0
    exit_code = schema_core.EXIT_OK if ok else schema_core.EXIT_GATE_BLOCK
    return {
        "ok": ok,
        "exit_code": exit_code,
        "total_citations": len(valid) + len(invalid),
        "valid": valid,
        "invalid": invalid,
    }
