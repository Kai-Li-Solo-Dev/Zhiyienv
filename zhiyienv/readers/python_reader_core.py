from __future__ import annotations

import ast
from dataclasses import dataclass, field
from operator import attrgetter

from zhiyienv.core.schema_core import (
    make_blind_spot,
    make_consumer,
    make_launch_edge,
    make_provider,
    normalize_snippet,
)

_SUBPROC_CALLS = {"run", "Popen", "call", "check_call", "check_output"}


@dataclass
class _ScanState:
    file_path: str
    content: str
    wrapper_calls: set[str]
    spawn_boundaries: dict
    consumers: list[dict] = field(default_factory=list)
    providers: list[dict] = field(default_factory=list)
    launch_edges: list[dict] = field(default_factory=list)
    blind_spots: list[dict] = field(default_factory=list)
    ordinals: dict[tuple[str, str, str, str], int] = field(default_factory=dict)
    os_aliases: set[str] = field(default_factory=lambda: {"os"})
    environ_aliases: set[str] = field(default_factory=lambda: {"os.environ", "os.environb"})
    getenv_aliases: set[str] = field(default_factory=lambda: {"os.getenv", "os.getenvb"})
    subproc_aliases: set[str] = field(default_factory=lambda: {"subprocess"})
    popen_aliases: set[str] = field(default_factory=set)
    pydantic_bases: set[str] = field(default_factory=lambda: {"BaseSettings"})
    alias_edges: list[tuple[str, ast.AST]] = field(default_factory=list)
    env_vars: dict[str, str] = field(default_factory=dict)
    handled_nodes: set[int] = field(default_factory=set)
    node_qual: dict[int, str] = field(default_factory=dict)


def extract_python_env(
    file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None
) -> dict:
    try:
        tree = ast.parse(content, filename=file_path)
    except (SyntaxError, ValueError) as exc:
        return {"consumers": [], "providers": [], "launch_edges": [], "blind_spots": [], "parse_error": str(exc)}
    state = _ScanState(file_path, content, set(next(filter(None, (wrapper_calls,)), ())), next(filter(None, (spawn_boundaries,)), {}))
    _collect_imports(tree, state)
    _collect_alias_edges(tree, state)
    _propagate_aliases(state)
    stack: list[tuple[ast.AST, str]] = [(tree, "<module>")]
    while stack:
        node, qual = stack.pop()
        state.node_qual[id(node)] = qual
        for fn in (_handle_proven_mutation, _handle_env_call, _handle_subscript_or_in, _handle_pydantic_class, _handle_subprocess_call):
            fn(node, qual, state)
        c_qual = qual
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            c_qual = {"<module>": node.name}.get(qual, f"{qual}.{node.name}")
        stack.extend((c, c_qual) for c in reversed(list(ast.iter_child_nodes(node))))
    _emit_residual_taint(tree, state)
    return {"consumers": state.consumers, "providers": state.providers, "launch_edges": state.launch_edges, "blind_spots": state.blind_spots, "parse_error": None}


def _node_snippet(node: ast.AST, state: _ScanState) -> str:
    return normalize_snippet(next(filter(None, (ast.get_source_segment(state.content, node),)), ""))


def _next_ordinal(state: _ScanState, fact_type: str, qual: str, kind: str, key: str) -> int:
    sig = (fact_type, qual, kind, key)
    idx = state.ordinals.get(sig, 0)
    state.ordinals[sig] = idx + 1
    return idx


def _collect_imports(tree: ast.AST, state: _ScanState) -> None:
    mod_map = {
        ("", "os"): state.os_aliases,
        ("", "subprocess"): state.subproc_aliases,
        ("os", "environ"): state.environ_aliases,
        ("os", "environb"): state.environ_aliases,
        ("os", "getenv"): state.getenv_aliases,
        ("os", "getenvb"): state.getenv_aliases,
        ("pydantic", "BaseSettings"): state.pydantic_bases,
        ("pydantic_settings", "BaseSettings"): state.pydantic_bases,
    }
    for name in _SUBPROC_CALLS:
        mod_map[("subprocess", name)] = state.popen_aliases
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        mod = next(filter(None, (getattr(node, "module", None),)), "")
        for a in node.names:
            bucket = mod_map.get((mod, a.name))
            if bucket is not None:
                bucket.add(next(filter(None, (a.asname, a.name)), ""))


def _collect_alias_edges(tree: ast.AST, state: _ScanState) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            tgt, val = {1: node.targets}.get(len(node.targets), [None])[0], node.value
        elif isinstance(node, ast.AnnAssign):
            tgt, val = node.target, node.value
        else:
            continue
        if all((val is not None, isinstance(tgt, ast.Name))):
            state.alias_edges.append((getattr(tgt, "id", ""), val))


def _expr_env_kind(node: ast.AST, state: _ScanState) -> str | None:
    if _is_env_ref(node, state):
        return "environ"
    if all((isinstance(node, ast.Name), getattr(node, "id", None) in state.getenv_aliases)):
        return "getenv"
    if isinstance(node, ast.Name):
        return state.env_vars.get(node.id)
    val = getattr(node, "value", None)
    if all((isinstance(node, ast.Attribute), isinstance(val, ast.Name), getattr(val, "id", None) in state.os_aliases, getattr(node, "attr", None) in {"getenv", "getenvb"})):
        return "getenv"
    if not isinstance(node, ast.Call):
        return None
    func, args = node.func, node.args
    is_copy = all((isinstance(func, ast.Attribute), getattr(func, "attr", None) == "copy", _is_env_ref(getattr(func, "value", node), state)))
    is_dict = all((isinstance(func, ast.Name), getattr(func, "id", None) == "dict", bool(args), _is_env_ref(next(iter(args), node), state)))
    return {True: "environ"}.get(any((is_copy, is_dict)))


def _propagate_aliases(state: _ScanState) -> None:
    changed = True
    while changed:
        changed = False
        for target, expr in state.alias_edges:
            kind = _expr_env_kind(expr, state)
            if all((bool(kind), state.env_vars.get(target) != kind)):
                state.env_vars[target] = str(kind)
                state.handled_nodes.add(id(expr))
                changed = True


def _is_env_ref(node: ast.AST, state: _ScanState) -> bool:
    if isinstance(node, ast.Name):
        return any((node.id in state.environ_aliases, state.env_vars.get(node.id) == "environ"))
    val = getattr(node, "value", None)
    return all((isinstance(node, ast.Attribute), isinstance(val, ast.Name), getattr(val, "id", None) in state.os_aliases, getattr(node, "attr", None) in {"environ", "environb"}))


def _handle_proven_mutation(node: ast.AST, qual: str, state: _ScanState) -> None:
    tgts = getattr(node, "targets", ())
    tgt0 = next(iter(tgts), None)
    if all((isinstance(node, ast.Assign), len(tgts) == 1, isinstance(tgt0, ast.Subscript), _is_env_ref(getattr(tgt0, "value", node), state))):
        state.handled_nodes.update({id(tgt0), id(getattr(tgt0, "value", node))})
    if isinstance(node, ast.Delete):
        for tgt in tgts:
            if all((isinstance(tgt, ast.Subscript), _is_env_ref(getattr(tgt, "value", node), state))):
                state.handled_nodes.update({id(tgt), id(getattr(tgt, "value", node))})
    fn = getattr(node, "func", None)
    if all((isinstance(node, ast.Call), isinstance(fn, ast.Attribute), _is_env_ref(getattr(fn, "value", node), state), getattr(fn, "attr", None) in {"setdefault", "update", "clear"})):
        state.handled_nodes.update({id(node), id(getattr(fn, "value", node))})


def _handle_env_call(node: ast.AST, qual: str, state: _ScanState) -> None:
    if any((not isinstance(node, ast.Call), id(node) in state.handled_nodes)):
        return
    fn = node.func
    is_getenv = _expr_env_kind(fn, state) == "getenv"
    is_attr = all((isinstance(fn, ast.Attribute), getattr(fn, "attr", None) in {"get", "pop"}, _is_env_ref(getattr(fn, "value", node), state)))
    if not any((is_getenv, is_attr, getattr(fn, "id", getattr(fn, "attr", "")) in state.wrapper_calls)):
        return
    state.handled_nodes.update({id(node), id(getattr(fn, "value", node))} if is_attr else {id(node)})
    arg0 = next(iter(node.args), None)
    if not all((isinstance(arg0, ast.Constant), isinstance(getattr(arg0, "value", None), str))):
        return
    key = getattr(arg0, "value", "")
    kind = next(filter(None, ({True: "os_getenv"}.get(is_getenv), {True: f"os_environ_{getattr(fn, 'attr', '')}"}.get(is_attr), "wrapper_call")))
    def_node = next(filter(None, (next(iter(node.args[1:2]), None), {kw.arg: kw.value for kw in node.keywords}.get("default"))), None)
    ord_n = _next_ordinal(state, "consumer", qual, kind, key)
    state.consumers.append(make_consumer(key=key, scope_id=f"file:{state.file_path}", kind=kind, file_path=state.file_path, enclosing_qualname=qual, line=node.lineno, norm_snippet=_node_snippet(node, state), had_default=def_node is not None, default={ast.Constant: getattr(def_node, "value", None)}.get(type(def_node)), ordinal=ord_n))


def _handle_subscript_or_in(node: ast.AST, qual: str, state: _ScanState) -> None:
    if all((isinstance(node, ast.Subscript), id(node) not in state.handled_nodes, isinstance(getattr(node, "ctx", None), ast.Load), _is_env_ref(getattr(node, "value", node), state))):
        state.handled_nodes.update({id(node), id(getattr(node, "value", node))})
        slc = getattr(node, "slice", None)
        if all((isinstance(slc, ast.Constant), isinstance(getattr(slc, "value", None), str))):
            key = getattr(slc, "value", "")
            ord_n = _next_ordinal(state, "consumer", qual, "os_environ_subscript", key)
            state.consumers.append(make_consumer(key=key, scope_id=f"file:{state.file_path}", kind="os_environ_subscript", file_path=state.file_path, enclosing_qualname=qual, line=node.lineno, norm_snippet=_node_snippet(node, state), had_default=False, default=None, ordinal=ord_n))
    ops, comps = getattr(node, "ops", ()), getattr(node, "comparators", ())
    if all((isinstance(node, ast.Compare), len(ops) == 1, isinstance(next(iter(ops), None), (ast.In, ast.NotIn)), _is_env_ref(next(iter(comps), node), state))):
        state.handled_nodes.add(id(comps[0]))
        left = getattr(node, "left", None)
        if all((isinstance(left, ast.Constant), isinstance(getattr(left, "value", None), str))):
            key = getattr(left, "value", "")
            ord_n = _next_ordinal(state, "consumer", qual, "os_environ_in", key)
            state.consumers.append(make_consumer(key=key, scope_id=f"file:{state.file_path}", kind="os_environ_in", file_path=state.file_path, enclosing_qualname=qual, line=node.lineno, norm_snippet=_node_snippet(node, state), had_default=False, default=None, ordinal=ord_n))


def _handle_pydantic_class(node: ast.AST, qual: str, state: _ScanState) -> None:
    if not isinstance(node, ast.ClassDef):
        return
    base_names = {getattr(b, "id", getattr(b, "attr", "")) for b in node.bases}
    if not (base_names & state.pydantic_bases):
        return
    class_qual = {"<module>": node.name}.get(qual, f"{qual}.{node.name}")
    for stmt in node.body:
        tgt = getattr(stmt, "target", None)
        name = getattr(tgt, "id", "_")
        if all((isinstance(stmt, ast.AnnAssign), isinstance(tgt, ast.Name), not name.startswith("_"), name != "model_config")):
            key = name.upper()
            ord_n = _next_ordinal(state, "consumer", class_qual, "pydantic_settings", key)
            val = {ast.Constant: getattr(stmt.value, "value", None)}.get(type(stmt.value))
            state.consumers.append(make_consumer(key=key, scope_id=f"file:{state.file_path}", kind="pydantic_settings", file_path=state.file_path, enclosing_qualname=class_qual, line=stmt.lineno, norm_snippet=_node_snippet(stmt, state), had_default=stmt.value is not None, default=val, ordinal=ord_n))


def _handle_subprocess_call(node: ast.AST, qual: str, state: _ScanState) -> None:
    if not isinstance(node, ast.Call):
        return
    fn, val = node.func, getattr(node.func, "value", None)
    is_direct = all((isinstance(fn, ast.Name), getattr(fn, "id", None) in state.popen_aliases))
    is_mod = all((isinstance(fn, ast.Attribute), isinstance(val, ast.Name), getattr(val, "id", None) in state.subproc_aliases, getattr(fn, "attr", None) in _SUBPROC_CALLS))
    if not any((is_direct, is_mod)):
        return
    env_kw = {kw.arg: kw.value for kw in node.keywords}.get("env")
    if env_kw is not None:
        if _extract_inline_env(env_kw, node, qual, state):
            return
    target_kind, target_ref = _resolve_argv_target(node, state)
    ord_n = _next_ordinal(state, "launch_edge", qual, target_kind, target_ref)
    state.launch_edges.append(make_launch_edge(source_scope=f"call:{state.file_path}:{node.lineno}", target_kind=target_kind, target_ref=target_ref, file_path=state.file_path, enclosing_qualname=qual, line=node.lineno, norm_snippet=_node_snippet(node, state), inherits_env=True, ordinal=ord_n))


def _extract_inline_env(expr: ast.AST, call_node: ast.Call, qual: str, state: _ScanState) -> bool:
    state.handled_nodes.add(id(expr))
    if _is_env_ref(expr, state):
        return True
    items = list(zip(getattr(expr, "keys", ()), getattr(expr, "values", ())))
    fn = getattr(expr, "func", None)
    if all((isinstance(expr, ast.Call), isinstance(fn, ast.Name), getattr(fn, "id", None) == "dict")):
        state.handled_nodes.update(map(id, expr.args))
        items = list(zip(map(ast.Constant, map(attrgetter("arg"), expr.keywords)), map(attrgetter("value"), expr.keywords)))
    elif not isinstance(expr, ast.Dict):
        ord_n = _next_ordinal(state, "blind_spot", qual, "indirect_spawn_env", "")
        state.blind_spots.append(make_blind_spot(rule_id="indirect_spawn_env", scope_id=f"call:{state.file_path}:{call_node.lineno}", file_path=state.file_path, enclosing_qualname=qual, line=call_node.lineno, norm_snippet=_node_snippet(call_node, state), detail="Unproven env reference", ordinal=ord_n))
        return False
    added = 0
    for k, v in items:
        state.handled_nodes.add(id(v))
        if all((isinstance(k, ast.Constant), isinstance(getattr(k, "value", None), str))):
            added += 1
            key = getattr(k, "value", "")
            ord_n = _next_ordinal(state, "provider", qual, "subprocess_env", key)
            state.providers.append(make_provider(key=key, scope_id=f"call:{state.file_path}:{call_node.lineno}", kind="subprocess_env", file_path=state.file_path, enclosing_qualname=qual, line=call_node.lineno, norm_snippet=_node_snippet(call_node, state), default={ast.Constant: getattr(v, "value", None)}.get(type(v)), ordinal=ord_n))
    return added == 0


def _resolve_argv_target(node: ast.Call, state: _ScanState) -> tuple[str, str]:
    kw_args = dict(zip(map(attrgetter("arg"), node.keywords), map(attrgetter("value"), node.keywords))).get("args")
    arg = next(filter(None, (next(iter(node.args), None), kw_args)), None)
    if all((isinstance(arg, ast.Constant), isinstance(getattr(arg, "value", None), str), bool(str(getattr(arg, "value", "")).strip()))):
        tok = str(getattr(arg, "value", "")).strip().split()[0]
        return ({True: "repo_target"}.get(any((tok.endswith((".py", ".sh")), tok in state.spawn_boundaries)), "external_binary"), tok)
    strs: list[str] = []
    for e in getattr(arg, "elts", ()):
        if all((isinstance(e, ast.Constant), isinstance(getattr(e, "value", None), str))):
            item = str(getattr(e, "value", ""))
            strs.append(item)
            if strs[-2:-1] == ["-m"]:
                return ("repo_target", item)
            if any((item.endswith((".py", ".sh")), item in state.spawn_boundaries)):
                return ("repo_target", item)
    return next(zip(("external_binary",), strs), ("dynamic_target", "<dynamic>"))


def _emit_residual_taint(tree: ast.AST, state: _ScanState) -> None:
    for node in ast.walk(tree):
        if any((id(node) in state.handled_nodes, isinstance(getattr(node, "ctx", None), ast.Store), not _is_env_ref(node, state))):
            continue
        state.handled_nodes.add(id(node))
        qual = state.node_qual.get(id(node), "<module>")
        ord_n = _next_ordinal(state, "blind_spot", qual, "residual_env_taint", "")
        state.blind_spots.append(make_blind_spot(rule_id="residual_env_taint", scope_id=f"file:{state.file_path}", file_path=state.file_path, enclosing_qualname=qual, line=getattr(node, "lineno", 1), norm_snippet=_node_snippet(node, state), detail="Unproven env reference", ordinal=ord_n))
