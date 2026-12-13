# model — Design

Pure data-contract unit for `zhiyienv`. It does no I/O and uses only the stdlib (`hashlib`, `re`). The constants `ROLES`, `VERDICTS`, `DECISION_STATUSES` and the compiled regexes `ENV_NAME_RE`, `NAME_PREFIX_RE`, `FINGERPRINT_RE` come from `import.txt`. Do not redefine them.

Shared conventions:
- Every validation failure raises `ValueError` through `require(cond, message)`. The exact message strings are given per function.
- "Non-empty str" always means `isinstance(x, str) and x.strip() != ""`, checked via `is_nonempty_str`.
- Regex checks use `PATTERN.fullmatch(value)`, never `re.match` with `$`. This prevents a trailing `"\n"` from being accepted.

## Validation helpers

### require
- 拿到：cond: bool, message: str
- 交出：None
- 要做的事：if `not cond`: `raise ValueError(message)`; otherwise return None; single `if`, no other logic.
- 例子：require(True, "x") -> None; require(False, "invalid var") -> raises ValueError("invalid var")

### is_nonempty_str
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `isinstance(value, str) and value.strip() != ""` as a single boolean expression.
- 例子："a" -> True; "  " -> False; "" -> False; None -> False; 5 -> False

### is_line_number
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `isinstance(value, int) and not isinstance(value, bool) and value >= 1` as a single boolean expression.
- 例子：1 -> True; 0 -> False; -3 -> False; True -> False; "1" -> False; None -> False

### is_optional_bool
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `value is None or isinstance(value, bool)`.
- 例子：None -> True; False -> True; 0 -> False; "true" -> False

### is_optional_str
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `value is None or isinstance(value, str)`; the empty string is allowed.
- 例子：None -> True; "" -> True; "x" -> True; 3 -> False

### is_optional_nonempty_str
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `value is None or is_nonempty_str(value)`; call `is_nonempty_str` rather than re-implementing it.
- 例子：None -> True; "web" -> True; " " -> False; "" -> False; 1 -> False

### is_dict_list
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `isinstance(value, list) and all(isinstance(item, dict) for item in value)`; use `all()` with a generator, no explicit loop.
- 例子：[] -> True; [{"a": 1}] -> True; [{"a": 1}, "x"] -> False; ({},) -> False; None -> False

### is_str_map
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `isinstance(value, dict) and all(is_nonempty_str(k) and is_nonempty_str(v) for k, v in value.items())`; use `all()` with a generator.
- 例子：{} -> True; {"default": "1.0"} -> True; {"default": ""} -> False; {"": "1"} -> False; {"a": 1} -> False; ["a"] -> False; None -> False

### normalize_str_list
- 拿到：values: object | None, field: str
- 交出：list[str]
- 要做的事：call `require(isinstance(values, list) and all(is_nonempty_str(v) for v in values), f"invalid {field}")`; return `sorted(set(values))`, which deduplicates and sorts in ascending order; values are not stripped.
- 例子：(["b.py", "a.py", "b.py"], "scanned") -> ["a.py", "b.py"]; ([], "readers") -> []; (["a", ""], "scanned") -> raises ValueError("invalid scanned"); (None, "readers") -> raises ValueError("invalid readers"); ("a", "scanned") -> raises ValueError("invalid scanned")

### check_records
- 拿到：records: object | None, keys: tuple, field: str
- 交出：list[dict]
- 要做的事：call `require(isinstance(records, list), f"invalid {field}")`; loop `for record in records:` and for each call `require(isinstance(record, dict) and all(is_nonempty_str(record.get(k)) for k in keys), f"invalid {field}")`; extra keys are allowed; return `list(records)`, a shallow copy in the original order with no sorting and no stripping.
- 例子：([{"path": "a.sh", "rule": "no_reader"}], ("path", "rule"), "unsupported") -> [{"path": "a.sh", "rule": "no_reader"}]; ([], ("path", "error"), "unreadable") -> []; ([{"path": "a"}], ("path", "rule"), "excluded") -> raises ValueError("invalid excluded"); ([{"path": "a", "rule": " "}], ("path", "rule"), "excluded") -> raises ValueError("invalid excluded"); (["a"], ("path", "reason"), "partial_parse") -> raises ValueError("invalid partial_parse"); (None, ("path", "rule"), "excluded") -> raises ValueError("invalid excluded")

## Requirement 1 — names & fingerprints

### is_valid_env_name
- 拿到：name: object | None
- 交出：bool
- 要做的事：return `isinstance(name, str) and ENV_NAME_RE.fullmatch(name) is not None`; use `fullmatch`, so a trailing newline is rejected.
- 例子："API_KEY" -> True; "_x1" -> True; "a" -> True; "1ABC" -> False; "A-B" -> False; "" -> False; "A\n" -> False; None -> False; 12 -> False

### is_valid_fingerprint
- 拿到：value: object | None
- 交出：bool
- 要做的事：return `isinstance(value, str) and FINGERPRINT_RE.fullmatch(value) is not None`; the hex must be lowercase and exactly 12 characters long.
- 例子："0123456789ab" -> True; "0123456789AB" -> False; "0123456789a" -> False; "0123456789abc" -> False; "g123456789ab" -> False; None -> False

### norm_fingerprint
- 拿到：text: object | None
- 交出：str
- 要做的事：call `require(isinstance(text, str), "text must be str")`; set `collapsed = " ".join(text.split())`; return `hashlib.sha256(collapsed.encode("utf-8")).hexdigest()[:12]`.
- 例子：norm_fingerprint("a  b\n") == norm_fingerprint("a b") -> True; norm_fingerprint("") == hashlib.sha256(b"").hexdigest()[:12] -> "e3b0c44298fc"; len(norm_fingerprint("x")) -> 12; norm_fingerprint(None) -> raises ValueError("text must be str")

## Requirement 2 — inline comment splitter

### count_preceding_backslashes
- 拿到：text: str, idx: int
- 交出：int
- 要做的事：set `n = 0` and `j = idx - 1`; repeat `while j >= 0 and text[j] == "\\"`: `n += 1; j -= 1`; return `n`.
- 例子：("a\\\\$", 3) -> 2; ("\\$", 1) -> 1; ("$", 0) -> 0; ("ab", 1) -> 0

### find_closing_quote
- 拿到：value: str, quote: str, start: int
- 交出：int
- 要做的事：loop `for j in range(start, len(value))`; return the first `j` where `value[j] == quote and count_preceding_backslashes(value, j) % 2 == 0`; if no such `j` exists, return `-1`.
- 例子：('"a # b" # c', '"', 1) -> 6; ('"a\\"b"', '"', 1) -> 5; ("'abc", "'", 1) -> -1; ('""', '"', 1) -> 1

### comment_scan_start
- 拿到：value: str
- 交出：int
- 要做的事：set `open_idx = len(value) - len(value.lstrip())`; if `open_idx < len(value) and value[open_idx] in "'\""`: set `close = find_closing_quote(value, value[open_idx], open_idx + 1)` and return `-1` if `close == -1`, otherwise `close + 1`; otherwise return `0`. A quote opens only at the first non-whitespace character; `-1` means "unclosed quote, no comment possible".
- 例子：'abc # c' -> 0; '"a # b" # c' -> 7; "  'x' #c" -> 5; '"a # b' -> -1; '' -> 0; '   ' -> 0; 'a"b' -> 0

### split_inline_comment
- 拿到：value: object | None
- 交出：tuple[str, str | None]
- 要做的事：call `require(isinstance(value, str), "value must be str")`; set `start = comment_scan_start(value)`; if `start == -1` return `(value, None)`; loop `for idx in range(max(start, 1), len(value))` (index 0 can never qualify because it has no preceding whitespace); at the first `idx` where `value[idx] == "#" and value[idx - 1].isspace() and count_preceding_backslashes(value, idx) % 2 == 0`, return `(value[:idx].rstrip(), value[idx:])`; after the loop, return `(value, None)`.
- 例子：'abc # c' -> ('abc', '# c'); 'abc #' -> ('abc', '#'); 'abc#c' -> ('abc#c', None); '"a # b" # c' -> ('"a # b"', '# c'); "'a # b'" -> ("'a # b'", None); '"a # b' -> ('"a # b', None); 'a\t#x' -> ('a', '#x'); ' # x' -> ('', '# x'); '#x' -> ('#x', None); '' -> ('', None); None -> raises ValueError("value must be str")

## Requirement 3 — substitution extractor

### find_matching_brace
- 拿到：text: str, open_idx: int
- 交出：int
- 要做的事：`open_idx` points at a `{`; set `depth = 0`; loop `for j in range(open_idx, len(text))`: if `text[j] == "{"` then `depth += 1`, elif `text[j] == "}"` then `depth -= 1` and, if `depth == 0`, return `j`; after the loop, return `-1`.
- 例子：("${A}", 1) -> 3; ("${A:-${B}}", 1) -> 9; ("${A:-${B}", 1) -> -1; ("${A", 1) -> -1

### read_substitution_at
- 拿到：text: str, i: int
- 交出：tuple[str, int]
- 要做的事：`text[i]` is `$`; braced case: if `text[i + 1:i + 2] == "{"`, check `find_matching_brace(text, i + 1) == -1` and return `("", i + 2)` if so; otherwise set `m = NAME_PREFIX_RE.match(text, i + 2)`, `name = m.group(0) if m else ""`, and return `(name, i + 2 + len(name))`. Do NOT jump to the closing brace, so the outer scan still sees nested `${...}` inside defaults. Plain case: set `m = NAME_PREFIX_RE.match(text, i + 1)`, `name = m.group(0) if m else ""`, and return `(name, i + 1 + len(name))`.
- 例子：("${A:-${B}}", 0) -> ("A", 3); ("${A:-${B}}", 5) -> ("B", 8); ("$HOME/x", 0) -> ("HOME", 5); ("${A", 0) -> ("", 2); ("$1", 0) -> ("", 1); ("$", 0) -> ("", 1); ("${:-x}", 0) -> ("", 2)

### collect_vars
- 拿到：text: str
- 交出：list[str]
- 要做的事：set `names = []` and `i = 0`; repeat `while i < len(text)`: if `text[i] != "$" or count_preceding_backslashes(text, i) % 2 == 1`, do `i += 1` and `continue`; otherwise call `name, i = read_substitution_at(text, i)` and, if `name`, `names.append(name)`; return `names` (raw order, duplicates kept).
- 例子："${A:-${B}}" -> ["A", "B"]; "$A $A" -> ["A", "A"]; "\\$A $B" -> ["B"]; "\\\\$A" -> ["A"]; "${A" -> []; "${A:-x} ${B" -> ["A"]; "" -> []

### extract_substitution_vars
- 拿到：value: object | None
- 交出：list[str]
- 要做的事：call `require(isinstance(value, str), "value must be str")`; set `s = value.strip()`; if `len(s) >= 2 and s[0] == "'" and s[-1] == "'"`, return `[]`; set `names = collect_vars(s)`; return `list(dict.fromkeys(n for n in names if is_valid_env_name(n)))`, which keeps first-appearance order with duplicates removed.
- 例子："${A:-${B}}" -> ["A", "B"]; "postgres://$USER:${PASS}@${HOST:-localhost}" -> ["USER", "PASS", "HOST"]; "${A:+x} ${B:=y} ${C:?err}" -> ["A", "B", "C"]; "$A ${A}" -> ["A"]; "'$A'" -> []; "  '${A}'  " -> []; "'$A" -> ["A"]; "\\$A" -> []; "${A" -> []; "plain" -> []; "" -> []; None -> raises ValueError("value must be str")

## Requirement 4 — Fact

### validate_fact_fields
- 拿到：var: object | None, boundary: object | None, role: object | None, file: object | None, line: object | None, snippet: object | None, required: object | None, default: object | None, service: object | None, is_override: object | None, source_rule: object | None
- 交出：None
- 要做的事：validate all Fact constructor inputs as a flat sequence of exactly 12 `require` calls, one per line, with no `if`, no loop, no try/except and no local variables. A straight-line sequence is simpler than an if/elif chain and keeps CCN at 3, from the two `and` operators. The calls run in this exact order: (1) `require(is_valid_env_name(var), "invalid var")`; (2) `require(is_nonempty_str(boundary), "invalid boundary")`; (3) `require(isinstance(role, str) and role in ROLES, "invalid role")` (the `isinstance` guard comes first so unhashable values like lists never reach `in`); (4) `require(is_nonempty_str(file), "invalid file")`; (5) `require(is_line_number(line), "invalid line")`; (6) `require(isinstance(snippet, str), "invalid snippet")`; (7) `require(isinstance(source_rule, str), "invalid source_rule")`; (8) `require(is_optional_bool(required), "invalid required")`; (9) `require(is_optional_str(default), "invalid default")`; (10) `require(is_optional_nonempty_str(service), "invalid service")`; (11) `require(isinstance(is_override, bool), "invalid is_override")`; (12) `require(not (role == "write" and required is not None), "write fact cannot set required")`. After the 12 calls, return None. Call the sibling helpers `require`, `is_valid_env_name`, `is_nonempty_str`, `is_line_number`, `is_optional_bool`, `is_optional_str` and `is_optional_nonempty_str` rather than re-implementing them. The first failing check raises its own message, so the order matters; for example, an invalid role is reported before any cross-field check. The function body is about 14 lines.
- 例子：("A", "b", "read", "f.py", 1, "s", None, None, None, False, "") -> None; ("A", "b", "write", "f.py", 1, "s", None, "d", "web", True, "r1") -> None; ("A", "b", "declare_commented", "f.py", 9, "", False, "", None, False, "") -> None; ("1A", "b", "read", "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid var"); (None, "b", "read", "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid var"); ("A", " ", "read", "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid boundary"); ("A", None, "read", "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid boundary"); ("A", "b", "get", "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid role"); ("A", "b", None, "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid role"); ("A", "b", ["read"], "f.py", 1, "s", None, None, None, False, "") -> raises ValueError("invalid role"); ("A", "b", "read", "", 1, "s", None, None, None, False, "") -> raises ValueError("invalid file"); ("A", "b", "read", None, 1, "s", None, None, None, False, "") -> raises ValueError("invalid file"); ("A", "b", "read", "f.py", True, "s", None, None, None, False, "") -> raises ValueError("invalid line"); ("A", "b", "read", "f.py", 0, "s", None, None, None, False, "") -> raises ValueError("invalid line"); ("A", "b", "read", "f.py", None, "s", None, None, None, False, "") -> raises ValueError("invalid line"); ("A", "b", "read", "f.py", 1, None, None, None, None, False, "") -> raises ValueError("invalid snippet"); ("A", "b", "read", "f.py", 1, "s", None, None, None, False, None) -> raises ValueError("invalid source_rule"); ("A", "b", "read", "f.py", 1, "s", 1, None, None, False, "") -> raises ValueError("invalid required"); ("A", "b", "read", "f.py", 1, "s", None, 5, None, False, "") -> raises ValueError("invalid default"); ("A", "b", "read", "f.py", 1, "s", None, None, "", False, "") -> raises ValueError("invalid service"); ("A", "b", "read", "f.py", 1, "s", None, None, " ", False, "") -> raises ValueError("invalid service"); ("A", "b", "read", "f.py", 1, "s", None, None, None, 0, "") -> raises ValueError("invalid is_override"); ("A", "b", "read", "f.py", 1, "s", None, None, None, None, "") -> raises ValueError("invalid is_override"); ("A", "b", "write", "f.py", 1, "s", True, None, None, False, "") -> raises ValueError("write fact cannot set required"); ("A", "b", "write", "f.py", 1, "s", False, None, None, False, "") -> raises ValueError("write fact cannot set required")

### make_fact
- 拿到：var: str, boundary: str, role: str, file: str, line: int, snippet: str, required: bool | None = None, default: str | None = None, service: str | None = None, is_override: bool = False, source_rule: str = ""
- 交出：dict
- 要做的事：first call `validate_fact_fields(var, boundary, role, file, line, snippet, required, default, service, is_override, source_rule)` with positional arguments in exactly this order, and do not re-check anything here. Then return one dict literal rather than building it key by key. The literal has exactly these 12 keys in this order, one per line: `"var": var`, `"boundary": boundary.strip()`, `"role": role`, `"file": file.strip()`, `"line": line`, `"snippet": snippet`, `"fingerprint": norm_fingerprint(snippet)`, `"required": required`, `"default": default`, `"service": service`, `"is_override": is_override`, `"source_rule": source_rule`. Only `boundary` and `file` are stripped. `var`, `role`, `snippet`, `default`, `service` (even with surrounding spaces) and `source_rule` are returned unchanged. The function has no `if`, no loop, CCN 1, and about 15 lines.
- 例子：make_fact("API_KEY", " backend ", "read", " app.py ", 3, "os.environ['API_KEY']", required=True) -> {"var": "API_KEY", "boundary": "backend", "role": "read", "file": "app.py", "line": 3, "snippet": "os.environ['API_KEY']", "fingerprint": norm_fingerprint("os.environ['API_KEY']"), "required": True, "default": None, "service": None, "is_override": False, "source_rule": ""}; make_fact("PORT", "web", "declare", "compose.yml", 7, "PORT: ${PORT:-80}", None, "80", " web ", True, "compose") -> {"var": "PORT", "boundary": "web", "role": "declare", "file": "compose.yml", "line": 7, "snippet": "PORT: ${PORT:-80}", "fingerprint": norm_fingerprint("PORT: ${PORT:-80}"), "required": None, "default": "80", "service": " web ", "is_override": True, "source_rule": "compose"}; make_fact("X", "b", "read", "f", 1, "s", service=None) -> {"var": "X", "boundary": "b", "role": "read", "file": "f", "line": 1, "snippet": "s", "fingerprint": norm_fingerprint("s"), "required": None, "default": None, "service": None, "is_override": False, "source_rule": ""}; make_fact("X", "b", "write", "f", 1, "s") -> {"var": "X", "boundary": "b", "role": "write", "file": "f", "line": 1, "snippet": "s", "fingerprint": norm_fingerprint("s"), "required": None, "default": None, "service": None, "is_override": False, "source_rule": ""}; make_fact("X", "b", "write", "f", 1, "s", required=False) -> raises ValueError("write fact cannot set required"); make_fact("X", " ", "read", "f", 1, "s") -> raises ValueError("invalid boundary"); make_fact("X", "b", "read", "f", 0, "s") -> raises ValueError("invalid line"); make_fact(None, "b", "read", "f", 1, "s") -> raises ValueError("invalid var"); make_fact("X", "b", "read", "f", 1, None) -> raises ValueError("invalid snippet"); make_fact("X", "b", "read", "f", 1, "s", default=None, service="") -> raises ValueError("invalid service")

### make_undecided
- 拿到：kind: str, boundary: str, file: str, line: int, snippet: str, reason: str = ""
- 交出：dict
- 要做的事：run six straight-line `require` calls in this exact order, with no `if`, no loop, and no local variables: (1) `require(is_nonempty_str(kind), "invalid kind")`; (2) `require(is_nonempty_str(boundary), "invalid boundary")`; (3) `require(is_nonempty_str(file), "invalid file")`; (4) `require(is_line_number(line), "invalid line")`; (5) `require(isinstance(snippet, str), "invalid snippet")`; (6) `require(isinstance(reason, str), "invalid reason")`. After all six pass, return one dict literal (not built key by key) with exactly these 7 keys in this order: `"kind": kind.strip()`, `"boundary": boundary.strip()`, `"file": file.strip()`, `"line": line`, `"snippet": snippet`, `"fingerprint": norm_fingerprint(snippet)`, `"reason": reason`. Only `kind`, `boundary`, and `file` are stripped; `snippet` and `reason` are returned verbatim (including surrounding spaces). Call the sibling helpers `require`, `is_nonempty_str`, `is_line_number`, and `norm_fingerprint` rather than re-implementing them. The first failing check raises its own message, so the order matters. The body is about 14 lines and CCN is 1.
- 例子：make_undecided(" dynamic_key ", "api", "a.py", 5, "os.environ[k]") -> {"kind": "dynamic_key", "boundary": "api", "file": "a.py", "line": 5, "snippet": "os.environ[k]", "fingerprint": norm_fingerprint("os.environ[k]"), "reason": ""}; make_undecided("k", " api ", " a.py ", 1, "s", " why ") -> {"kind": "k", "boundary": "api", "file": "a.py", "line": 1, "snippet": "s", "fingerprint": norm_fingerprint("s"), "reason": " why "}; make_undecided("", "api", "a.py", 5, "s") -> raises ValueError("invalid kind"); make_undecided("k", None, "a.py", 5, "s") -> raises ValueError("invalid boundary"); make_undecided("k", "api", " ", 5, "s") -> raises ValueError("invalid file"); make_undecided("k", "api", "a.py", False, "s") -> raises ValueError("invalid line"); make_undecided("k", "api", "a.py", 0, "s") -> raises ValueError("invalid line"); make_undecided("k", "api", "a.py", None, "s") -> raises ValueError("invalid line"); make_undecided("k", "api", "a.py", 1, None) -> raises ValueError("invalid snippet"); make_undecided("k", "api", "a.py", 1, "s", None) -> raises ValueError("invalid reason")

### validate_verdict_fields
- 拿到：var: object | None, boundary: object | None, verdict: object | None, evidence: object | None, rule_id: object | None, detail: object | None, required: object | None, decision: object | None
- 交出：None
- 要做的事：make exactly 9 straight-line `require` calls, one per line, with no `if`, no loop, no try/except and no local variables. The calls run in this exact order: (1) `require(is_valid_env_name(var), "invalid var")`; (2) `require(is_nonempty_str(boundary), "invalid boundary")`; (3) `require(is_nonempty_str(rule_id), "invalid rule_id")`; (4) `require(isinstance(verdict, str) and verdict in VERDICTS, "invalid verdict")` (the `isinstance` guard comes first so unhashable values like lists never reach `in`); (5) `require(isinstance(detail, str), "invalid detail")`; (6) `require(is_optional_bool(required), "invalid required")`; (7) `require(is_dict_list(evidence), "invalid evidence")`; (8) `require(decision is None or isinstance(decision, dict), "invalid decision")`; (9) `require(verdict == "aligned" or len(evidence) > 0, "non-aligned verdict needs evidence")`. After the 9 calls, return None. The evidence-list check (7) comes before the `len(evidence)` check (9), so `len` is always safe. Call the sibling helpers `require`, `is_valid_env_name`, `is_nonempty_str`, `is_optional_bool` and `is_dict_list` rather than re-implementing them. The first failing check raises its own message, so the order matters. The body is about 11 lines and CCN is 4 (from the three boolean operators).
- 例子：("A", "api", "aligned", [], "r1", "", None, None) -> None; ("A", "api", "undecided", [{"file": "a.py"}], "r1", "d", True, {"status": "accepted"}) -> None; ("1A", "api", "aligned", [], "r1", "", None, None) -> raises ValueError("invalid var"); ("A", "", "aligned", [], "r1", "", None, None) -> raises ValueError("invalid boundary"); ("A", "api", "aligned", [], " ", "", None, None) -> raises ValueError("invalid rule_id"); ("A", "api", "bad", [{}], "r1", "", None, None) -> raises ValueError("invalid verdict"); ("A", "api", None, [{}], "r1", "", None, None) -> raises ValueError("invalid verdict"); ("A", "api", "aligned", [], "r1", None, None, None) -> raises ValueError("invalid detail"); ("A", "api", "aligned", [], "r1", "", "yes", None) -> raises ValueError("invalid required"); ("A", "api", "aligned", [1], "r1", "", None, None) -> raises ValueError("invalid evidence"); ("A", "api", "aligned", None, "r1", "", None, None) -> raises ValueError("invalid evidence"); ("A", "api", "aligned", [], "r1", "", None, "x") -> raises ValueError("invalid decision"); ("A", "api", "aligned", [], "r1", "", None, []) -> raises ValueError("invalid decision"); ("A", "api", "missing_declaration", [], "r1", "", None, None) -> raises ValueError("non-aligned verdict needs evidence")

### make_verdict
- 拿到：var: str, boundary: str, verdict: str, evidence: list[dict], rule_id: str, detail: str = "", required: bool | None = None, decision: dict | None = None
- 交出：dict
- 要做的事：first call `validate_verdict_fields(var, boundary, verdict, evidence, rule_id, detail, required, decision)` with positional arguments in exactly this order, and do not re-check anything here. Then set `b = boundary.strip()`. Return one dict literal (not built key by key) with exactly these 9 keys in this order: `"finding_id": f"{b}::{var}"`, `"var": var`, `"boundary": b`, `"verdict": verdict`, `"evidence": list(evidence)` (a shallow copy in the same order), `"rule_id": rule_id.strip()`, `"detail": detail`, `"required": required`, `"decision": decision`. Only `boundary` (via `b`) and `rule_id` are stripped; `var`, `verdict`, `detail`, `required`, `decision` and the evidence items are returned unchanged. There are no `if` statements, no loops, CCN 1, and about 13 lines.
- 例子：make_verdict("DB_URL", " api ", "missing_declaration", [{"file": "a.py", "line": 2}], " r.missing ") -> {"finding_id": "api::DB_URL", "var": "DB_URL", "boundary": "api", "verdict": "missing_declaration", "evidence": [{"file": "a.py", "line": 2}], "rule_id": "r.missing", "detail": "", "required": None, "decision": None}; make_verdict("A", "api", "aligned", [], "r") -> {"finding_id": "api::A", "var": "A", "boundary": "api", "verdict": "aligned", "evidence": [], "rule_id": "r", "detail": "", "required": None, "decision": None}; make_verdict("A", "w", "undecided", [{"k": 1}], "r", "dyn", False, {"status": "accepted"}) -> {"finding_id": "w::A", "var": "A", "boundary": "w", "verdict": "undecided", "evidence": [{"k": 1}], "rule_id": "r", "detail": "dyn", "required": False, "decision": {"status": "accepted"}}; make_verdict("A", "  api  ", "aligned", [], " r ") -> {"finding_id": "api::A", "var": "A", "boundary": "api", "verdict": "aligned", "evidence": [], "rule_id": "r", "detail": "", "required": None, "decision": None}; make_verdict("A", "api", "undecided", [], "r") -> raises ValueError("non-aligned verdict needs evidence"); make_verdict("A", "api", "aligned", [], " ") -> raises ValueError("invalid rule_id"); make_verdict("A", "api", "aligned", [], "r", decision=[]) -> raises ValueError("invalid decision"); make_verdict("A", "api", "aligned", None, "r") -> raises ValueError("invalid evidence")

### make_decision
- 拿到：finding_id: str, fingerprint: str, status: str, reason: str, target_boundary: str | None = None
- 交出：dict
- 要做的事：make four straight-line `require` calls in this exact order: (1) `require(is_nonempty_str(finding_id), "invalid finding_id")`; (2) `require(is_nonempty_str(reason), "invalid reason")`; (3) `require(is_valid_fingerprint(fingerprint), "invalid fingerprint")`; (4) `require(isinstance(status, str) and status in DECISION_STATUSES, "invalid status")` (the `isinstance` guard comes first so unhashable values like lists never reach `in`). Then use exactly one `if/else`: if `status == "assigned_boundary"`, call `require(is_nonempty_str(target_boundary), "assigned_boundary needs target_boundary")` and set `tb = target_boundary.strip()`; otherwise call `require(target_boundary is None, "target_boundary must be None")` and set `tb = None`. Return one dict literal with exactly these 5 keys in this order: `"finding_id": finding_id.strip()`, `"fingerprint": fingerprint`, `"status": status`, `"reason": reason.strip()`, `"target_boundary": tb`. Only `finding_id`, `reason`, and the assigned `target_boundary` are stripped; `fingerprint` and `status` are returned unchanged. Call the sibling helpers `require`, `is_nonempty_str` and `is_valid_fingerprint` rather than re-implementing them. The body is about 15 lines and CCN is 2.
- 例子：make_decision(" api::A ", "0123456789ab", "accepted", " ok ") -> {"finding_id": "api::A", "fingerprint": "0123456789ab", "status": "accepted", "reason": "ok", "target_boundary": None}; make_decision("api::A", "0123456789ab", "assigned_boundary", "moved", " worker ") -> {"finding_id": "api::A", "fingerprint": "0123456789ab", "status": "assigned_boundary", "reason": "moved", "target_boundary": "worker"}; make_decision("api::A", "0123456789ab", "external", "r") -> {"finding_id": "api::A", "fingerprint": "0123456789ab", "status": "external", "reason": "r", "target_boundary": None}; make_decision("api::A", "0123456789ab", "assigned_boundary", "r", None) -> raises ValueError("assigned_boundary needs target_boundary"); make_decision("api::A", "0123456789ab", "assigned_boundary", "r", "  ") -> raises ValueError("assigned_boundary needs target_boundary"); make_decision("api::A", "0123456789ab", "accepted", "r", "x") -> raises ValueError("target_boundary must be None"); make_decision("api::A", "0123456789ab", "accepted", "r", "") -> raises ValueError("target_boundary must be None"); make_decision(" ", "0123456789ab", "accepted", "r") -> raises ValueError("invalid finding_id"); make_decision("api::A", "0123456789ab", "accepted", " ") -> raises ValueError("invalid reason"); make_decision("api::A", "XYZ", "accepted", "r") -> raises ValueError("invalid fingerprint"); make_decision("api::A", None, "accepted", "r") -> raises ValueError("invalid fingerprint"); make_decision("api::A", "0123456789ab", "nope", "r") -> raises ValueError("invalid status"); make_decision("api::A", "0123456789ab", None, "r") -> raises ValueError("invalid status")

### make_coverage
- 拿到：scanned: list[str] | None, excluded: list[dict] | None, unsupported: list[dict] | None, partial_parse: list[dict] | None, unreadable: list[dict] | None, undecided_count: int = 0
- 交出：dict
- 要做的事：run these steps in this exact order, with no `if` statements and no loops: (1) `s = normalize_str_list(scanned, "scanned")` (deduplicates and sorts ascending); (2) `ex = check_records(excluded, ("path", "rule"), "excluded")`; (3) `un = check_records(unsupported, ("path", "rule"), "unsupported")`; (4) `pp = check_records(partial_parse, ("path", "reason"), "partial_parse")`; (5) `ur = check_records(unreadable, ("path", "error"), "unreadable")`; (6) `require(isinstance(undecided_count, int) and not isinstance(undecided_count, bool) and undecided_count >= 0, "invalid undecided_count")`. Then return one dict literal (not built key by key) with exactly these 11 keys in this order: `"scanned_count": len(s)`, `"excluded_count": len(ex)`, `"unsupported_count": len(un)`, `"partial_parse_count": len(pp)`, `"unreadable_count": len(ur)`, `"undecided_count": undecided_count`, `"scanned": s`, `"excluded": ex`, `"unsupported": un`, `"partial_parse": pp`, `"unreadable": ur`. Call the sibling helpers `normalize_str_list`, `check_records`, and `require` rather than re-implementing them. The first failing step raises its own message, so the order matters: for example `make_coverage([], [{"path": "x"}], [], [], [], -1)` raises `ValueError("invalid excluded")` because step 2 runs before step 6. The body is about 18 lines and CCN is 3 (from the two `and` operators in step 6).
- 例子：make_coverage([], [], [], [], []) -> {"scanned_count": 0, "excluded_count": 0, "unsupported_count": 0, "partial_parse_count": 0, "unreadable_count": 0, "undecided_count": 0, "scanned": [], "excluded": [], "unsupported": [], "partial_parse": [], "unreadable": []}; make_coverage(["b.py", "a.py", "b.py"], [{"path": "x", "rule": "r"}], [{"path": "y.sh", "rule": "no_reader"}], [], [{"path": "z", "error": "e"}], 3) -> {"scanned_count": 2, "excluded_count": 1, "unsupported_count": 1, "partial_parse_count": 0, "unreadable_count": 1, "undecided_count": 3, "scanned": ["a.py", "b.py"], "excluded": [{"path": "x", "rule": "r"}], "unsupported": [{"path": "y.sh", "rule": "no_reader"}], "partial_parse": [], "unreadable": [{"path": "z", "error": "e"}]}; make_coverage(None, [], [], [], []) -> raises ValueError("invalid scanned"); make_coverage([], [{"path": "x"}], [], [], []) -> raises ValueError("invalid excluded"); make_coverage([], [], [{"path": "x", "rule": " "}], [], []) -> raises ValueError("invalid unsupported"); make_coverage([], [], [], [{"path": "x", "reason": ""}], []) -> raises ValueError("invalid partial_parse"); make_coverage([], [], [], [], [{"path": "x"}]) -> raises ValueError("invalid unreadable"); make_coverage([], [], [], [], [], -1) -> raises ValueError("invalid undecided_count"); make_coverage([], [], [], [], [], True) -> raises ValueError("invalid undecided_count")

### make_provenance
- 拿到：tool_version: str | None, rule_sets: dict | None, readers: list[str] | None
- 交出：dict
- 要做的事：run these steps in this exact order, with no `if` statements and no loops: `require(is_nonempty_str(tool_version), "invalid tool_version")`; `require(is_str_map(rule_sets), "invalid rule_sets")`; `r = normalize_str_list(readers, "readers")`. Then return a dict literal (not built key by key) with exactly these 3 keys in order: `"tool_version": tool_version.strip()`, `"rule_sets": dict(sorted(rule_sets.items()))` (sorted by key, keys and values not stripped), `"readers": r`. Call the sibling helpers `require`, `is_str_map`, and `normalize_str_list` rather than re-implementing them. The first failing step raises its own message, so the order matters. The body is about 6 lines and CCN is 1.
- 例子：make_provenance(" 0.1.0 ", {"zeta": "2", "default": "1"}, ["python", "dotenv", "python"]) -> {"tool_version": "0.1.0", "rule_sets": {"default": "1", "zeta": "2"}, "readers": ["dotenv", "python"]}; make_provenance("1", {}, []) -> {"tool_version": "1", "rule_sets": {}, "readers": []}; make_provenance("", {}, []) -> raises ValueError("invalid tool_version"); make_provenance(None, {}, []) -> raises ValueError("invalid tool_version"); make_provenance("1", {"a": ""}, []) -> raises ValueError("invalid rule_sets"); make_provenance("1", None, []) -> raises ValueError("invalid rule_sets"); make_provenance("1", {}, [""]) -> raises ValueError("invalid readers"); make_provenance("1", {}, None) -> raises ValueError("invalid readers")

## Dry run

The following input is traced end to end:

```
make_fact("DB_URL", " api ", "declare", ".env.example", 4, "DB_URL=${HOST:-x}  # db")
```

1. `validate_fact_fields` passes: the name is valid, the role is in `ROLES`, and the line is 4.
2. The boundary becomes `"api"`.
3. The fingerprint is `norm_fingerprint("DB_URL=${HOST:-x}  # db")`, which collapses to `"DB_URL=${HOST:-x} # db"` and returns 12 hex characters.

A reader module would separately call `split_inline_comment("${HOST:-x}  # db")`:
- `comment_scan_start` returns 0 (no leading quote).
- The `#` at index 12 is preceded by a space.
- The result is `("${HOST:-x}", "# db")`.

It would then call `extract_substitution_vars("${HOST:-x}")`, which returns `["HOST"]`.

There is no format conversion anywhere in this unit: all paths, names, and snippets pass through verbatim except for the documented `.strip()` calls.

## Requirement Coverage
- 1: ROLES, VERDICTS, DECISION_STATUSES (import.txt), is_valid_env_name, is_valid_fingerprint, norm_fingerprint, require
- 2: split_inline_comment, comment_scan_start, find_closing_quote, count_preceding_backslashes, require
- 3: extract_substitution_vars, collect_vars, read_substitution_at, find_matching_brace, count_preceding_backslashes, is_valid_env_name
- 4: make_fact, validate_fact_fields, require, is_nonempty_str, is_line_number, is_optional_bool, is_optional_str, is_optional_nonempty_str, norm_fingerprint
- 5: make_undecided, require, is_nonempty_str, is_line_number, norm_fingerprint
- 6: make_verdict, validate_verdict_fields, require, is_nonempty_str, is_optional_bool, is_dict_list
- 7: make_decision, require, is_nonempty_str, is_valid_fingerprint
- 8: make_coverage, make_provenance, normalize_str_list, check_records, is_str_map, require
