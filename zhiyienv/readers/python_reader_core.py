from __future__ import annotations
import ast
from zhiyienv.core import schema_core
_SUBPROCESS_FNS: frozenset[str] = frozenset({"run", "Popen", "call", "check_call", "check_output"})
_INTERPRETERS: frozenset[str] = frozenset({"python", "python3", "sys.executable", "node", "sh", "bash"})
def _validate_wrappers(wrapper_calls: list[str] | None) -> None:
    if wrapper_calls is None:
        return
    if not isinstance(wrapper_calls, list) or not all(isinstance(w, str) and w for w in wrapper_calls):
        raise ValueError("wrapper_calls must be a list of non-empty strs")
def _validate_inputs(file_path: str, content: str, wrapper_calls: list[str] | None, spawn_boundaries: dict | None) -> None:
    if not isinstance(file_path, str) or not file_path or not isinstance(content, str):
        raise ValueError("file_path must be a non-empty str and content must be a str")
    _validate_wrappers(wrapper_calls)
    if spawn_boundaries is not None and not isinstance(spawn_boundaries, dict):
        raise ValueError("spawn_boundaries must be a dict or None")
def _qualname_for(scope_stack: list[str]) -> str:
    return ".".join(scope_stack) if scope_stack else "<module>"
def _snippet_for(content: str, lines: list[str], node: ast.AST) -> str:
    seg = ast.get_source_segment(content, node)
    return schema_core.normalize_snippet(seg if seg else lines[node.lineno - 1])
def _is_os_attr(node: ast.AST, attr: str) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == attr and isinstance(node.value, ast.Name) and node.value.id == "os"
def _is_compound_env(node: ast.AST, aliases: set[str]) -> bool:
    if isinstance(node, ast.IfExp):
        return _is_env_expr(node.body, aliases) or _is_env_expr(node.orelse, aliases)
    if isinstance(node, ast.BoolOp):
        return any(_is_env_expr(v, aliases) for v in node.values)
    return isinstance(node, ast.NamedExpr) and _is_env_expr(node.value, aliases)
def _is_dict_env_call(node: ast.AST, aliases: set[str]) -> bool:
    return isinstance(node, ast.Call) and bool(node.args) and isinstance(node.func, ast.Name) and node.func.id == "dict" and _is_env_expr(node.args[0], aliases)
def _is_env_expr(node: ast.AST, aliases: set[str]) -> bool:
    if _is_os_attr(node, "environ") or (isinstance(node, ast.Name) and node.id in aliases):
        return True
    if isinstance(node, (ast.IfExp, ast.BoolOp, ast.NamedExpr)):
        return _is_compound_env(node, aliases)
    return _is_dict_env_call(node, aliases)
def _add_default_aliases(pairs: list[tuple[ast.arg, ast.AST | None]], aliases: set[str]) -> bool:
    changed = False
    for arg, dflt in pairs:
        if dflt is not None and _is_env_expr(dflt, aliases) and arg.arg not in aliases:
            aliases.add(arg.arg)
            changed = True
    return changed
def _collect_fn_defaults(fn_node: ast.AST, aliases: set[str]) -> bool:
    args = fn_node.args  # type: ignore[attr-defined]
    pos = args.posonlyargs + args.args
    c1 = _add_default_aliases(list(zip(pos[len(pos) - len(args.defaults) :], args.defaults)), aliases)
    c2 = _add_default_aliases(list(zip(args.kwonlyargs, args.kw_defaults)), aliases)
    return c1 or c2
def _add_target_aliases(targets: list[ast.AST], aliases: set[str]) -> bool:
    changed = False
    for tgt in targets:
        if isinstance(tgt, ast.Name) and tgt.id not in aliases:
            aliases.add(tgt.id)
            changed = True
    return changed
def _collect_assign_alias(node: ast.AST, aliases: set[str], consumed_ids: set[int]) -> bool:
    val = getattr(node, "value", None)
    if val is None or not _is_env_expr(val, aliases):
        return False
    _mark_tree(val, consumed_ids)
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]  # type: ignore[attr-defined]
    return _add_target_aliases(targets, aliases)
def _collect_step(node: ast.AST, aliases: set[str], consumed_ids: set[int]) -> bool:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return _collect_fn_defaults(node, aliases)
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
        return _collect_assign_alias(node, aliases, consumed_ids)
    return False
def _collect_aliases(tree: ast.AST, consumed_ids: set[int]) -> set[str]:
    aliases: set[str] = set()
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if _collect_step(node, aliases, consumed_ids):
                changed = True
    return aliases
def _extract_default(node: ast.AST | None) -> tuple[bool, object]:
    if node is None:
        return False, None
    if isinstance(node, ast.Constant) and (node.value is None or isinstance(node.value, (str, int, float, bool))):
        return True, node.value
    return True, None
def _mark_tree(node: ast.AST, consumed_ids: set[int]) -> None:
    for sub in ast.walk(node):
        consumed_ids.add(id(sub))
def _emit_consumer(state: dict, kind: str, key: str, node: ast.AST, qualname: str, metadata: dict) -> None:
    dedup_key = (qualname, node.lineno, key)
    if dedup_key in state["seen_line_keys"]:
        return
    state["seen_line_keys"].add(dedup_key)
    ord_key = ("boundary_consumers", "env_var", state["file_path"], qualname, kind, key)
    ordinal = state["ordinals"].get(ord_key, 0)
    state["ordinals"][ord_key] = ordinal + 1
    fact = schema_core.make_boundary_fact(
        "boundary_consumers", "env_var", key, "app_runtime", kind, state["file_path"],
        qualname, node.lineno, _snippet_for(state["content"], state["lines"], node),
        origin="static", ordinal=ordinal, metadata=metadata,
    )
    state["consumers"].append(fact)
def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
        return node.value
    return None
def _call_default_node(node: ast.Call) -> ast.AST | None:
    return node.args[1] if len(node.args) > 1 else {kw.arg: kw.value for kw in node.keywords}.get("default")
def _scan_getenv(node: ast.Call, key: str, dflt: tuple[bool, object], qualname: str, state: dict) -> bool:
    func = node.func
    if not (_is_os_attr(func, "getenv") or (isinstance(func, ast.Name) and func.id == "getenv")):
        return False
    _mark_tree(func, state["consumed_ids"])
    _emit_consumer(state, "os_getenv", key, node, qualname, {"had_default": dflt[0], "default": dflt[1]})
    return True
def _scan_environ_method(node: ast.Call, key: str, dflt: tuple[bool, object], qualname: str, state: dict) -> bool:
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in ("get", "pop", "setdefault") or not _is_env_expr(func.value, state["aliases"]):
        return False
    _mark_tree(func, state["consumed_ids"])
    if func.attr == "setdefault":
        state["consumed_ids"].add(id(node))
        return True
    _emit_consumer(state, f"environ_{func.attr}", key, node, qualname, {"had_default": dflt[0], "default": dflt[1]})
    return True
def _first_str_arg(node: ast.Call) -> str | None:
    return _const_str(node.args[0]) if node.args else None
def _scan_call_consumer(node: ast.Call, qualname: str, state: dict) -> bool:
    key = _first_str_arg(node)
    if key is None:
        return False
    dflt = _extract_default(_call_default_node(node))
    if _scan_getenv(node, key, dflt, qualname, state) or _scan_environ_method(node, key, dflt, qualname, state):
        return True
    if isinstance(node.func, ast.Name) and node.func.id in state["wrappers"]:
        _emit_consumer(state, "wrapper_call", key, node, qualname, {"had_default": dflt[0], "default": dflt[1], "wrapper": node.func.id})
        return True
    return False
def _scan_subscript(node: ast.AST, qualname: str, state: dict) -> bool:
    if not isinstance(node, ast.Subscript) or not isinstance(node.ctx, (ast.Load, ast.Store, ast.Del)):
        return False
    key = _const_str(node.slice)
    if key and _is_env_expr(node.value, state["aliases"]):
        state["consumed_ids"].add(id(node))
        _mark_tree(node.value, state["consumed_ids"])
        if isinstance(node.ctx, ast.Load):
            _emit_consumer(state, "environ_subscript", key, node, qualname, {"had_default": False, "default": None})
        return True
    return False
def _scan_compare_in(node: ast.AST, qualname: str, state: dict) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], (ast.In, ast.NotIn)):
        return False
    key = _const_str(node.left)
    if not key or not _is_env_expr(node.comparators[0], state["aliases"]):
        return False
    _mark_tree(node.comparators[0], state["consumed_ids"])
    _emit_consumer(state, "environ_in", key, node, qualname, {"had_default": False, "default": None})
    return True
def _scan_subscript_in(node: ast.AST, qualname: str, state: dict) -> bool:
    return _scan_subscript(node, qualname, state) or _scan_compare_in(node, qualname, state)
def _dict_env_prefix(val: ast.Dict) -> str | None:
    for k, v in zip(val.keys, val.values):
        if _const_str(k) == "env_prefix":
            return _const_str(v)
    return None
def _prefix_from_model_config(val: ast.AST) -> str | None:
    if isinstance(val, ast.Call):
        v = _kw_arg(val, "env_prefix")
        return _const_str(v) if v is not None else None
    return _dict_env_prefix(val) if isinstance(val, ast.Dict) else None
def _has_target_name(targets: list[ast.AST], name: str) -> bool:
    return any(isinstance(t, ast.Name) and t.id == name for t in targets)
def _config_cls_prefix(cls_node: ast.ClassDef) -> str | None:
    for sub in cls_node.body:
        if isinstance(sub, ast.Assign) and _has_target_name(sub.targets, "env_prefix"):
            return _const_str(sub.value)
    return None
def _stmt_env_prefix(stmt: ast.AST) -> str | None:
    if isinstance(stmt, ast.Assign) and _has_target_name(stmt.targets, "model_config"):
        return _prefix_from_model_config(stmt.value)
    if isinstance(stmt, ast.ClassDef) and stmt.name == "Config":
        return _config_cls_prefix(stmt)
    return None
def _extract_env_prefix(cls_node: ast.ClassDef) -> str:
    for stmt in cls_node.body:
        found = _stmt_env_prefix(stmt)
        if found is not None:
            return found
    return ""
def _is_pydantic_settings(cls_node: ast.ClassDef) -> bool:
    return "BaseSettings" in [b.id if isinstance(b, ast.Name) else getattr(b, "attr", None) for b in cls_node.bases]
def _scan_pydantic_class(cls_node: ast.ClassDef, scope_stack: list[str], state: dict) -> None:
    if not _is_pydantic_settings(cls_node):
        return
    env_prefix, qualname = _extract_env_prefix(cls_node), _qualname_for(scope_stack + [cls_node.name])
    for stmt in cls_node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id != "model_config":
            field = stmt.target.id
            had_dflt, dflt_val = _extract_default(stmt.value)
            _emit_consumer(state, "pydantic_settings", f"{env_prefix}{field}".upper(), stmt, qualname, {"had_default": had_dflt, "default": dflt_val, "field_name": field, "env_prefix": env_prefix})
def _argv_elt_str(elt: ast.AST) -> str | None:
    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
        return elt.value
    return "sys.executable" if ast.unparse(elt) == "sys.executable" else None
def _kw_arg(call_node: ast.Call, name: str) -> ast.AST | None:
    return next((kw.value for kw in call_node.keywords if kw.arg == name), None)
def _extract_argv(call_node: ast.Call) -> list[str] | None:
    arg_node = (call_node.args + [_kw_arg(call_node, "args")])[0]
    if isinstance(arg_node, ast.Constant) and isinstance(arg_node.value, str):
        return [arg_node.value]
    if isinstance(arg_node, (ast.List, ast.Tuple)):
        items = list(map(_argv_elt_str, arg_node.elts))
        if items and None not in items:
            return items  # type: ignore[return-value]
    return None
def _interp_boundary(argv: list[str]) -> str | None:
    rest = list(filter(lambda a: a not in ("-u", "-B"), argv[1:]))
    if rest and rest[0] == "-m" and len(rest) > 1:
        return f"child_process:{rest[1]}"
    return None if not rest or rest[0].startswith("-") else f"child_process:{rest[0]}"
def _resolve_spawn_boundary(argv: list[str] | None, spawn_boundaries: dict) -> str | None:
    if not argv:
        return None
    if argv[0] in spawn_boundaries:
        return str(spawn_boundaries[argv[0]])
    return "external_process" if argv[0] not in _INTERPRETERS else _interp_boundary(argv)
def _literal_str_keys(keys: list[ast.AST | None]) -> list[str]:
    return [k.value for k in keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
def _dict_env_keys(env_node: ast.Dict, aliases: set[str]) -> tuple[bool, list[str]]:
    if any(k is None and _is_env_expr(v, aliases) for k, v in zip(env_node.keys, env_node.values)):
        return True, _literal_str_keys(env_node.keys)
    return False, []
def _extract_inline_env_keys(env_node: ast.AST, aliases: set[str]) -> tuple[bool, list[str]]:
    if _is_dict_env_call(env_node, aliases):
        return True, list(filter(None, (kw.arg for kw in env_node.keywords)))  # type: ignore[attr-defined]
    if isinstance(env_node, ast.Dict):
        return _dict_env_keys(env_node, aliases)
    return False, []
def _emit_subprocess_facts(node: ast.Call, fn_name: str, keys: list[str], qualname: str, state: dict) -> None:
    snippet = _snippet_for(state["content"], state["lines"], node)
    boundary = _resolve_spawn_boundary(_extract_argv(node), state["spawn_boundaries"])
    if boundary is None:
        state["blind_spots"].append(schema_core.make_blind_spot("env_var", "dynamic_spawn_target", state["file_path"], qualname, node.lineno, snippet, "unknown_spawn", "Cannot statically resolve subprocess target argv"))
        return
    for key in keys:
        state["providers"].append(schema_core.make_boundary_fact("boundary_providers", "env_var", key, boundary, "subprocess_env", state["file_path"], qualname, node.lineno, snippet, origin="static", ordinal=0, metadata={"spawn_fn": f"subprocess.{fn_name}"}))
def _subprocess_fn_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Attribute) and node.func.attr in _SUBPROCESS_FNS:
        if isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess":
            return node.func.attr
    return None
def _scan_subprocess_call(node: ast.Call, qualname: str, state: dict) -> bool:
    fn_name = _subprocess_fn_name(node)
    if fn_name is None:
        return False
    env_val = _kw_arg(node, "env")
    if env_val is None:
        return False
    if isinstance(env_val, ast.Name):
        _mark_tree(env_val, state["consumed_ids"])
        snippet = _snippet_for(state["content"], state["lines"], node)
        state["blind_spots"].append(schema_core.make_blind_spot("env_var", "indirect_spawn_env", state["file_path"], qualname, node.lineno, snippet, "unknown_spawn", f"Indirect env variable '{env_val.id}' passed to subprocess.{fn_name}"))
        return True
    is_inline, keys = _extract_inline_env_keys(env_val, state["aliases"])
    if is_inline:
        _mark_tree(env_val, state["consumed_ids"])
        if keys:
            _emit_subprocess_facts(node, fn_name, keys, qualname, state)
    return is_inline
def _split_scope(stmt: ast.AST, nodes: list[ast.AST], scopes: list[ast.AST]) -> None:
    nodes.append(stmt)
    for child in ast.iter_child_nodes(stmt):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scopes.append(child)
        else:
            _split_scope(child, nodes, scopes)
def _scan_scope_nodes(nodes: list[ast.AST], qualname: str, state: dict) -> None:
    for node in nodes:
        if isinstance(node, ast.Call) and not _scan_subprocess_call(node, qualname, state):
            _scan_call_consumer(node, qualname, state)
        if isinstance(node, (ast.Subscript, ast.Compare)):
            _scan_subscript_in(node, qualname, state)
def _walk_scope(stmts: list[ast.AST], scope_stack: list[str], state: dict) -> None:
    qualname = _qualname_for(scope_stack)
    for stmt in stmts:
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if isinstance(stmt, ast.ClassDef):
                _scan_pydantic_class(stmt, scope_stack, state)
            _walk_scope(stmt.body, scope_stack + [stmt.name], state)
            continue
        nodes, scopes = [], []
        _split_scope(stmt, nodes, scopes)
        _scan_scope_nodes(nodes, qualname, state)
        for sub in scopes:
            _walk_scope([sub], scope_stack, state)
def _is_env_ref(node: ast.AST, aliases: set[str], consumed_ids: set[int]) -> bool:
    if id(node) in consumed_ids:
        return False
    if _is_os_attr(node, "environ") or _is_os_attr(node, "getenv"):
        return True
    return isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in aliases
def _is_env_call_node(node: ast.Call, aliases: set[str], consumed_ids: set[int]) -> bool:
    func = node.func
    return _is_env_ref(func, aliases, consumed_ids) or (isinstance(func, ast.Attribute) and _is_env_ref(func.value, aliases, consumed_ids))
def _residual_target(node: ast.AST, aliases: set[str], consumed_ids: set[int]) -> tuple[bool, str | None]:
    if isinstance(node, ast.Call) and _is_env_call_node(node, aliases, consumed_ids):
        return True, schema_core.normalize_snippet(ast.unparse(node))
    if isinstance(node, ast.Subscript) and _is_env_ref(node.value, aliases, consumed_ids):
        return True, schema_core.normalize_snippet(ast.unparse(node))
    return (True, None) if _is_env_ref(node, aliases, consumed_ids) else (False, None)
def _emit_residual_nodes(nodes: list[ast.AST], qualname: str, state: dict) -> None:
    for node in nodes:
        if id(node) in state["consumed_ids"]:
            continue
        matched, unparsed = _residual_target(node, state["aliases"], state["consumed_ids"])
        if not matched:
            continue
        _mark_tree(node, state["consumed_ids"])
        snippet = unparsed if unparsed is not None else _snippet_for(state["content"], state["lines"], node)
        state["blind_spots"].append(schema_core.make_blind_spot("env_var", "residual_env_taint", state["file_path"], qualname, node.lineno, snippet, "app_runtime", f"Unproven env reference: {snippet}"))
def _scan_residual_taint(stmts: list[ast.AST], scope_stack: list[str], state: dict) -> None:
    qualname = _qualname_for(scope_stack)
    for stmt in stmts:
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            _scan_residual_taint(stmt.body, scope_stack + [stmt.name], state)
            continue
        nodes, scopes = [], []
        _split_scope(stmt, nodes, scopes)
        _emit_residual_nodes(nodes, qualname, state)
        for sub in scopes:
            _scan_residual_taint([sub], scope_stack, state)
def extract_python_env(
    file_path: str, content: str, wrapper_calls: list[str] | None = None, spawn_boundaries: dict | None = None,
) -> dict:
    _validate_inputs(file_path, content, wrapper_calls, spawn_boundaries)
    try:
        tree = ast.parse(content)
    except SyntaxError as exc:
        return {"consumers": [], "providers": [], "blind_spots": [], "parse_error": str(exc)}
    consumed_ids: set[int] = set()
    state: dict = {
        "file_path": file_path, "content": content, "lines": content.splitlines() or [""],
        "wrappers": set(wrapper_calls or []), "spawn_boundaries": dict(spawn_boundaries or {}),
        "aliases": _collect_aliases(tree, consumed_ids), "consumed_ids": consumed_ids,
        "consumers": [], "providers": [], "blind_spots": [], "seen_line_keys": set(), "ordinals": {},
    }
    _walk_scope(tree.body, [], state)
    _scan_residual_taint(tree.body, [], state)
    return {"consumers": state["consumers"], "providers": state["providers"], "blind_spots": state["blind_spots"], "parse_error": None}
