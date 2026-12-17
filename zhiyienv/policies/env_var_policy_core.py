from __future__ import annotations

import fnmatch

from zhiyienv.core import schema_core
from zhiyienv.policies import env_var_rules_core

_VALID_OPS: tuple[str, ...] = ("get", "getitem", "contains", "pop", "iter")
_VALID_SCOPES: tuple[str, ...] = ("app", "third_party_sdk", "test", "stdlib_or_runner")
_VALID_MODES: tuple[str, ...] = ("service", "cli", "library")


def _validate_dict_list(items: object, name: str) -> list[dict]:
    if not isinstance(items, list):
        raise ValueError(f"{name} must be a list")
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{name}[{idx}] must be a dict")
    return list(items)


def _validate_ingest_record(
    record: object, source_name: object, config: object
) -> tuple[dict, dict | None]:
    if not all((isinstance(source_name, str), source_name, isinstance(record, dict))):
        raise ValueError("source_name must be non-empty str and record must be a dict")
    if not isinstance(config, (dict, type(None))):
        raise ValueError("config must be a dict or None")
    checks = (
        ("key", all((isinstance(record.get("key"), str), record.get("key")))),
        ("op", record.get("op") in _VALID_OPS),
        ("had_default", isinstance(record.get("had_default"), bool)),
        ("was_set", isinstance(record.get("was_set"), bool)),
        ("caller_scope", record.get("caller_scope") in _VALID_SCOPES),
        ("caller_file", isinstance(record.get("caller_file"), str)),
        ("caller_qualname", isinstance(record.get("caller_qualname"), str)),
        ("line", all((isinstance(record.get("line"), int), not isinstance(record.get("line"), bool)))),
    )
    for field, ok in checks:
        if not ok:
            raise ValueError(f"invalid ingest record field: {field}")
    if record["line"] < 0:
        raise ValueError("invalid ingest record field: line")
    return record, config


def _compute_ingest_blocking(caller_scope: str, key: str, was_set: bool, cfg: dict) -> bool:
    if caller_scope == "third_party_sdk":
        return bool(was_set or cfg.get("strict_third_party_env", False) is True)
    if caller_scope == "test":
        return bool(cfg.get("strict_test_env", False) is True)
    return not env_var_rules_core.is_os_builtin_key(key)


def filter_ingest_record(
    record: dict, source_name: str, config: dict | None = None
) -> dict | None:
    rec, raw_cfg = _validate_ingest_record(record, source_name, config)
    cfg = raw_cfg if raw_cfg is not None else {}
    scope = rec["caller_scope"]
    if scope == "stdlib_or_runner":
        return None
    caller_file, caller_qualname = rec["caller_file"], rec["caller_qualname"]
    if not caller_file or not caller_qualname:
        raise ValueError("caller_file and caller_qualname must be non-empty when promoted")
    key, op, had_default, was_set = rec["key"], rec["op"], rec["had_default"], rec["was_set"]
    blocking = _compute_ingest_blocking(scope, key, was_set, cfg)
    boundary = env_var_rules_core.classify_key_boundary(key, "app_runtime")
    fact = schema_core.make_boundary_fact(
        "boundary_consumers", "env_var", key, boundary, f"ingest_{op}",
        caller_file, caller_qualname, rec["line"], f"{op}({key})",
        origin="ingest",
        metadata={"op": op, "had_default": had_default, "was_set": was_set,
                  "caller_scope": scope, "source_name": source_name, "blocking": blocking},
    )
    evidence = {"key": key, "op": op, "was_set": was_set, "source_name": source_name,
                "caller_file": caller_file, "caller_qualname": caller_qualname}
    return {"action": "consumer", "fact": fact, "evidence": evidence}


def attach_runtime_evidence(
    blind_spots: list[dict], runtime_evidence: list[dict]
) -> list[dict]:
    bs_list = _validate_dict_list(blind_spots, "blind_spots")
    ev_list = _validate_dict_list(runtime_evidence, "runtime_evidence")
    out: list[dict] = []
    for bs in bs_list:
        target = (bs.get("file"), bs.get("enclosing_qualname"))
        matched = list(filter(lambda ev: (ev.get("caller_file"), ev.get("caller_qualname")) == target, ev_list))
        copied = dict(bs)
        existing = bs.get("runtime_evidence")
        copied["runtime_evidence"] = list(existing if isinstance(existing, list) else ()) + matched
        out.append(copied)
    return out


def _matches_child_pattern(file_path: str, pattern: str) -> bool:
    if not all((pattern, file_path)):
        return False
    prefix = pattern.rstrip("/") + "/"
    return file_path == pattern or file_path.startswith(prefix) or fnmatch.fnmatchcase(file_path, pattern)


def provider_satisfies_consumer(provider: dict, consumer: dict) -> bool:
    if not all((isinstance(provider, dict), isinstance(consumer, dict))):
        raise ValueError("provider and consumer must be dicts")
    p_bound = provider.get("boundary")
    c_bound = consumer.get("boundary")
    if not all((isinstance(p_bound, str), p_bound)):
        return False
    if p_bound == c_bound:
        return True
    if c_bound == "app_runtime" and p_bound.startswith("child_process:"):
        return _matches_child_pattern(str(consumer.get("file", "")), p_bound[14:])
    return False


def _is_exempt_fact(fact: dict) -> bool:
    if fact.get("boundary") in env_var_rules_core.EXEMPT_BOUNDARIES:
        return True
    key = fact.get("key")
    return isinstance(key, str) and bool(key) and env_var_rules_core.is_os_builtin_key(key)


def _missing_is_blocking(consumer: dict, mode: str) -> bool:
    meta = consumer.get("metadata")
    meta_dict = meta if isinstance(meta, dict) else {}
    if mode == "library" or meta_dict.get("blocking") is False:
        return False
    return mode == "service" or meta_dict.get("had_default") is False


def _evaluate_consumer(consumer: dict, providers: list[dict], mode: str) -> dict:
    key, boundary = consumer["key"], consumer["boundary"]
    matched = list(filter(lambda p: (p.get("key"), True) == (key, provider_satisfies_consumer(p, consumer)), providers))
    if not matched:
        return schema_core.make_verdict(
            consumer["fact_id"], "env_var", key, boundary, "missing_declaration",
            _missing_is_blocking(consumer, mode), "missing_declaration",
            f"Missing declaration for env var '{key}' in boundary '{boundary}'",
            [f"{consumer['file']}:{consumer['line']}"], "rule", "open",
        )
    ev, p_defs = [f"consumer:{consumer['fact_id']}"], set()
    for p in matched:
        ev.append(f"provider:{p['fact_id']}")
        p_defs.add(p.get("metadata", {}).get("default"))
    c_def = consumer.get("metadata", {}).get("default")
    if all((c_def is not None, p_defs - {None, c_def})):
        return schema_core.make_verdict(
            consumer["fact_id"], "env_var", key, boundary,
            "default_conflict", True, "default_conflict",
            f"default conflict for {key}", ev, "rule", "open",
        )
    return schema_core.make_verdict(
        consumer["fact_id"], "env_var", key, boundary,
        "aligned", False, "aligned", f"aligned for {key}", ev, "rule", "confirmed",
    )


def _same_scope_blind_spot_ids(provider: dict, blind_spots: list[dict]) -> list[str]:
    p_bound = provider.get("boundary")
    ids: list[str] = []
    for bs in blind_spots:
        if bs.get("boundary") in (p_bound, "app_runtime"):
            ids.append(bs["fact_id"])
    return ids


def _evaluate_unused_provider(provider: dict, blind_spots: list[dict], mode: str) -> dict:
    key, boundary = provider["key"], provider["boundary"]
    bs_ids = _same_scope_blind_spot_ids(provider, blind_spots)
    if bs_ids:
        ev = [f"{provider['file']}:{provider['line']}"] + list(map(lambda bid: f"blind_spot:{bid}", bs_ids))
        return schema_core.make_verdict(
            provider["fact_id"], "env_var", key, boundary,
            "unused_declaration", False, "unused_declaration",
            f"Unused declaration for env var '{key}' in boundary '{boundary}' (downgraded due to unresolved blind spots)",
            ev, "unchecked", "needs-info",
        )
    return schema_core.make_verdict(
        provider["fact_id"], "env_var", key, boundary,
        "unused_declaration", mode != "library", "unused_declaration",
        f"unused declaration for {key}", [f"provider:{provider['fact_id']}"], "rule", "open",
    )


def classify_env_verdicts(
    consumers: list[dict],
    providers: list[dict],
    blind_spots: list[dict],
    mode: str = "service",
    config: dict | None = None,
) -> list[dict]:
    if mode not in _VALID_MODES or not isinstance(config, (dict, type(None))):
        raise ValueError("invalid mode or config")
    c_list = list(filter(lambda c: not _is_exempt_fact(c), _validate_dict_list(consumers, "consumers")))
    p_list = list(filter(lambda p: not _is_exempt_fact(p), _validate_dict_list(providers, "providers")))
    bs_list = _validate_dict_list(blind_spots, "blind_spots")
    verdicts = list(map(lambda c: _evaluate_consumer(c, p_list, mode), c_list))
    for p in p_list:
        if not any(map(lambda c: p.get("key") == c.get("key") and provider_satisfies_consumer(p, c), c_list)):
            verdicts.append(_evaluate_unused_provider(p, bs_list, mode))
    return verdicts
