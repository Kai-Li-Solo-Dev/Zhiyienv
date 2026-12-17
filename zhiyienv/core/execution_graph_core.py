from collections import deque
from fnmatch import fnmatchcase

_CODE_EXTS = (
    ".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".rs", ".go", ".rb", ".php", ".java", ".kt", ".cs",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".sh", ".bash", ".zsh",
)


def _norm_path(path: str) -> str:
    norm = path.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _is_code_file(path: str) -> bool:
    lower = _norm_path(path).lower()
    if not lower or lower.endswith((".d.ts", ".pyc")):
        return False
    return lower.endswith(_CODE_EXTS)


def _add_fact_scopes(
    facts: list[dict], known: set[str], code_scopes: set[str], cargo_scopes: set[str]
) -> None:
    for fact in facts:
        scope_id = fact.get("scope_id", "")
        if not scope_id:
            continue
        known.add(scope_id)
        if scope_id.startswith("file:") and _is_code_file(scope_id[5:]):
            code_scopes.add(scope_id)
        if scope_id.startswith("cargo_build:"):
            cargo_scopes.add(scope_id)


def _add_scanned_scopes(
    scanned_files: list[str], known: set[str], code_scopes: set[str], cargo_scopes: set[str]
) -> None:
    for raw in scanned_files:
        norm = _norm_path(raw)
        if not norm:
            continue
        base = norm.rsplit("/", 1)[-1]
        if base == "build.rs":
            scope = f"cargo_build:{norm}"
            known.add(scope)
            cargo_scopes.add(scope)
            continue
        if (base + ".").startswith(".env."):
            known.add(f"dotenv:{norm}")
            continue
        scope = f"file:{norm}"
        known.add(scope)
        if _is_code_file(norm):
            code_scopes.add(scope)


def _collect_known_scopes(
    consumers: list[dict], providers: list[dict], scanned_files: list[str]
) -> tuple[set[str], set[str], set[str]]:
    known: set[str] = set()
    code_scopes: set[str] = set()
    cargo_scopes: set[str] = set()
    _add_fact_scopes(consumers, known, code_scopes, cargo_scopes)
    _add_fact_scopes(providers, known, code_scopes, cargo_scopes)
    _add_scanned_scopes(scanned_files, known, code_scopes, cargo_scopes)
    return known, code_scopes, cargo_scopes


def _resolve_module_target(target_ref: str, known: set[str]) -> set[str]:
    if "/" in target_ref or ":" in target_ref:
        return set()
    mod_path = target_ref.replace(".", "/")
    candidates = (
        f"file:{mod_path}.py",
        f"file:{mod_path}/__init__.py",
        f"file:src/{mod_path}.py",
        f"file:src/{mod_path}/__init__.py",
    )
    return {cand for cand in candidates if cand in known}


def _resolve_prefixed_target(target_ref: str, known: set[str]) -> set[str]:
    raw = target_ref.split(":", 1)[1] if target_ref.startswith(("file:", "cargo_build:")) else target_ref
    norm = _norm_path(raw)
    if not norm:
        return set()
    return {s for s in (f"file:{norm}", f"cargo_build:{norm}") if s in known}


def _resolve_glob_or_module(target_ref: str, known: set[str]) -> set[str]:
    if any(ch in target_ref for ch in "*?["):
        pat = target_ref if ":" in target_ref else f"file:{_norm_path(target_ref)}"
        return {s for s in known if fnmatchcase(s, pat)}
    return _resolve_module_target(target_ref, known)


def _resolve_repo_target(
    target_ref: str, known: set[str], code_scopes: set[str], cargo_scopes: set[str]
) -> set[str]:
    if not target_ref:
        return set()
    if target_ref == "repo:root":
        return set(code_scopes)
    if target_ref == "cargo_build":
        return set(cargo_scopes)
    if target_ref in known:
        return {target_ref}
    prefixed = _resolve_prefixed_target(target_ref, known)
    if prefixed:
        return prefixed
    return _resolve_glob_or_module(target_ref, known)


def _build_spawn_edges(spawn_boundaries: dict[str, str] | None) -> list[dict]:
    if not spawn_boundaries:
        return []
    edges: list[dict] = []
    for raw_src, tgt in spawn_boundaries.items():
        src = raw_src if ":" in raw_src else f"file:{_norm_path(raw_src)}"
        if src and tgt:
            edges.append({
                "source_scope": src,
                "target_kind": "repo_target",
                "target_ref": tgt,
                "inherits_env": True,
            })
    return edges


def _record_repo_edge(
    edge: dict, resolved: set[str], adj: dict[str, set[str]], owned_by_orch: set[str]
) -> None:
    src = edge.get("source_scope", "")
    if edge.get("inherits_env", True):
        adj.setdefault(src, set()).update(resolved)
    if src.startswith(("compose:", "dockerfile:", "gha:")) and edge.get("target_ref") != "repo:root":
        owned_by_orch.update(resolved)


def _dispatch_edge(
    edge: dict, known: set[str], code_scopes: set[str], cargo_scopes: set[str],
    adj: dict[str, set[str]], ext_targets: dict[str, set[str]],
    owned_by_orch: set[str], unresolved: list[dict],
) -> None:
    src = edge.get("source_scope", "")
    kind = edge.get("target_kind", "repo_target")
    ref = edge.get("target_ref", "")
    if "" in (src, ref):
        unresolved.append(edge)
        return
    if kind == "external_binary":
        if edge.get("inherits_env", True):
            ext_targets.setdefault(src, set()).add(ref)
        return
    if kind == "repo_target":
        resolved = _resolve_repo_target(ref, known, code_scopes, cargo_scopes)
        if resolved:
            _record_repo_edge(edge, resolved, adj, owned_by_orch)
        else:
            unresolved.append(edge)
        return
    unresolved.append(edge)


def _index_edges(
    launch_edges: list[dict],
    spawn_boundaries: dict[str, str] | None,
    known: set[str],
    code_scopes: set[str],
    cargo_scopes: set[str],
) -> tuple[dict[str, set[str]], dict[str, set[str]], set[str], list[dict]]:
    adj: dict[str, set[str]] = {}
    ext_targets: dict[str, set[str]] = {}
    owned_by_orch: set[str] = set()
    unresolved: list[dict] = []
    all_edges = list(launch_edges) + _build_spawn_edges(spawn_boundaries)
    for edge in all_edges:
        if edge.get("source_scope"):
            known.add(edge["source_scope"])
        ref = edge.get("target_ref", "")
        if ref.startswith(("gha:", "compose:", "dockerfile:", "call:")):
            known.add(ref)
    for edge in all_edges:
        _dispatch_edge(edge, known, code_scopes, cargo_scopes, adj, ext_targets, owned_by_orch, unresolved)
    return adj, ext_targets, owned_by_orch, unresolved


def _find_root_dotenv_scopes(known: set[str], adj: dict[str, set[str]]) -> set[str]:
    result: set[str] = set()
    for scope in known:
        if scope.startswith("dotenv:") and "/" not in scope[7:] and not adj.get(scope):
            result.add(scope)
    return result


def _apply_implicit_root(
    known: set[str], code_scopes: set[str], adj: dict[str, set[str]], owned_by_orch: set[str]
) -> bool:
    root_envs = _find_root_dotenv_scopes(known, adj)
    unowned_code = code_scopes - owned_by_orch
    if not root_envs or not unowned_code:
        return False
    for env_scope in root_envs:
        adj.setdefault(env_scope, set()).add("root:app_runtime")
    adj.setdefault("root:app_runtime", set()).update(unowned_code)
    return True


def _bfs_reachable(start_scope: str, adj: dict[str, set[str]]) -> set[str]:
    visited: set[str] = {start_scope}
    queue: deque[str] = deque([start_scope])
    while queue:
        current = queue.popleft()
        for nxt in adj.get(current, ()):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return visited


def _map_provider_reachability(
    scope_providers: dict[str, list[dict]],
    scope_consumers: dict[str, list[dict]],
    adj: dict[str, set[str]],
    ext_targets: dict[str, set[str]],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    reached_consumers: dict[str, list[str]] = {}
    reached_externals: dict[str, list[str]] = {}
    for p_scope, p_list in scope_providers.items():
        c_ids: set[str] = set()
        e_targets: set[str] = set()
        for s in _bfs_reachable(p_scope, adj):
            c_ids.update(c["fact_id"] for c in scope_consumers.get(s, ()))
            e_targets.update(ext_targets.get(s, ()))
        sorted_c = sorted(c_ids)
        sorted_e = sorted(e_targets)
        for prov in p_list:
            pid = prov["fact_id"]
            reached_consumers[pid] = list(sorted_c)
            reached_externals[pid] = list(sorted_e)
    return reached_consumers, reached_externals


def _group_facts_by_scope(facts: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for fact in facts:
        scope_id = fact.get("scope_id", "")
        if scope_id:
            grouped.setdefault(scope_id, []).append(fact)
    return grouped


def build_execution_graph(
    consumers: list[dict],
    providers: list[dict],
    launch_edges: list[dict],
    scanned_files: list[str],
    spawn_boundaries: dict[str, str] | None = None,
) -> dict:
    known, code_scopes, cargo_scopes = _collect_known_scopes(consumers, providers, scanned_files)
    adj, ext_targets, owned_by_orch, unresolved = _index_edges(
        launch_edges, spawn_boundaries, known, code_scopes, cargo_scopes
    )
    implicit_root_active = _apply_implicit_root(known, code_scopes, adj, owned_by_orch)
    scope_providers = _group_facts_by_scope(providers)
    scope_consumers = _group_facts_by_scope(consumers)
    reached_consumers, reached_externals = _map_provider_reachability(
        scope_providers, scope_consumers, adj, ext_targets
    )
    return {
        "scope_providers": scope_providers,
        "provider_reached_consumers": reached_consumers,
        "provider_external_targets": reached_externals,
        "implicit_root_active": implicit_root_active,
        "unresolved_edges": unresolved,
    }


def provider_reaches_consumer(graph: dict, provider: dict, consumer: dict) -> bool:
    reached = graph.get("provider_reached_consumers", {})
    return consumer["fact_id"] in reached.get(provider["fact_id"], ())


def scope_launches_external(graph: dict, scope_id: str) -> bool:
    ext = graph.get("provider_external_targets", {})
    return any(ext.get(p["fact_id"]) for p in graph.get("scope_providers", {}).get(scope_id, ()))
