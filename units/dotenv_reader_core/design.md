# Unit Design: `dotenv_reader_core`

- **Module Path**: `zhiyienv/readers/dotenv_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Imports**: `from __future__ import annotations`, `import re`, `from zhiyienv.core import schema_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module total `<= 350` lines (~165 lines).

## Fact Schema Contract (`extract_dotenv`)

Every extracted declaration emits a `boundary_providers` fact via `schema_core.make_boundary_fact(...)`:

- `domain_type`: `"boundary_providers"`
- `contract_kind`: `"env_var"`
- `origin`: `"static"`
- `boundary`: caller-supplied `boundary` (default `"app_runtime"`, validated non-empty `str`)
- `file`: caller-supplied `file_path` (validated non-empty `str`)
- `key`: matched env variable name (`[A-Za-z_][A-Za-z0-9_]*`)
- `line`: 1-based line number in `content` after BOM removal
- `kind`:
  - `"dotenv_declare"` for active lines (`KEY=VALUE` or `export KEY=VALUE`)
  - `"dotenv_commented_declare"` for commented template lines (`# KEY=VALUE` or `# export KEY=VALUE`)
- `enclosing_qualname`:
  - Defaults to `"dotenv:root"` at start of file.
  - Updated to `f"dotenv:{section}"` when a section header comment `# [section]` is encountered (trimmed `section`; empty `# []` resets to `"dotenv:root"`).
- `norm_snippet`:
  - `schema_core.normalize_snippet(raw_line)` (collapses whitespace runs to a single space and strips outer whitespace on the raw source line).
- `metadata`:
  - Active declaration: `{"default": parsed_val, "commented": False}`
  - Commented declaration: `{"default": parsed_val, "commented": True}`
  - Where `parsed_val = split_dotenv_value(raw_value)`.
- `ordinal`:
  - `0`-based counter per unique `(enclosing_qualname, kind, key)` within a single `extract_dotenv` call so duplicate keys in the same section receive distinct `fact_id` values (`<sha1_12>`, `<sha1_12>#1`, ...).
- Return value: `{"consumers": [], "providers": providers, "blind_spots": []}` ordered deterministically by `line`.

## Regex & Constants

- `_ACTIVE_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")`
- `_COMMENTED_LINE_RE = re.compile(r"^\s*#\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")`
- `_SECTION_RE = re.compile(r"^#\s*\[([^\[\]\n]*)\]\s*$")`
- `_SUBST_RE = re.compile(r"(?<!\\)\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:-|-)([^}]*)|:\?[^}]*)?\}")`
- `_INLINE_COMMENT_RE = re.compile(r"\s+#.*$")`
- `_DOUBLE_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t"}`

## Function Specifications

### Public Functions

1. **`split_dotenv_value(raw_value: str) -> str`** (`CC=5`, `nesting=2`, `lines=9`)
   - Validates `isinstance(raw_value, str)` via `_require_str_arg` (raises `ValueError` otherwise).
   - Strips outer whitespace.
   - If `len(stripped) >= 2` and `stripped[0]` is `"` or `'`:
     - Finds matching unescaped closing quote via `_find_closing_quote(stripped, quote_char)`.
     - Checks trailing remainder via `_is_valid_trailing` (empty or starts with `#` after `.strip()`).
     - If valid, returns `_unescape_quoted(stripped[1:end_idx], quote_char)`.
   - Otherwise falls back to `_strip_inline_comment(stripped)`.

2. **`extract_substitutions(value: str) -> list[dict]`** (`CC=3`, `nesting=1`, `lines=16`)
   - Validates `isinstance(value, str)` via `_require_str_arg` (raises `ValueError` otherwise).
   - Iterates `_SUBST_RE.finditer(value)` in left-to-right order.
   - For `${VAR:-default}` and `${VAR-default}`, sets `has_default=True` and `default=group(3)` (empty string `""` if `${VAR:-}`).
   - For `${VAR}` and `${VAR:?err}`, sets `has_default=False` and `default=None`.
   - Returns list of `{"key": key, "has_default": has_default, "default": default}`.

3. **`extract_dotenv(file_path: str, content: str, boundary: str = "app_runtime") -> dict`** (`CC=5`, `nesting=2`, `lines=24`)
   - Validates non-empty `file_path`, `isinstance(content, str)`, non-empty `boundary` via `_require_str_arg` (raises `ValueError` otherwise).
   - Strips leading UTF-8 BOM via `content.removeprefix("\ufeff")`.
   - Initializes `qualname = "dotenv:root"`, `providers = []`, `seen = {}`.
   - Loops `enumerate(text.splitlines(), start=1)`:
     - Skips blank lines.
     - Updates `qualname` on `_parse_section_header(stripped)`.
     - Parses active/commented env declarations via `_parse_env_line(raw_line)` and appends `_build_provider_fact(...)`.
   - Returns `{"consumers": [], "providers": providers, "blind_spots": []}`.

### Helper Functions

4. **`_require_str_arg(value: object, name: str, non_empty: bool = False) -> str`** (`CC=4`, `nesting=1`, `lines=7`)
   - Raises `ValueError(f"{name} must be a str")` if not `isinstance(value, str)`.
   - If `non_empty` and `not value.strip()`, raises `ValueError(f"{name} must be a non-empty str")`.

5. **`_find_closing_quote(text: str, quote_char: str) -> int`** (`CC=5`, `nesting=3`, `lines=12`)
   - Scans `text[1:]` tracking `escaped` state on `\`; returns index of first unescaped `quote_char`, or `-1`.

6. **`_is_valid_trailing(trailing: str) -> bool`** (`CC=2`, `nesting=0`, `lines=3`)
   - Returns `True` if `trailing.strip()` is empty or starts with `"#"`.

7. **`_unescape_quoted(inner: str, quote_char: str) -> str`** (`CC=5`, `nesting=2`, `lines=15`)
   - For double quotes, resolves `_DOUBLE_ESCAPES` (`\\`, `\"`, `\n`, `\r`, `\t`); for single quotes, resolves `\\` and `\'`. Preserves unknown backslash sequences verbatim.

8. **`_strip_inline_comment(text: str) -> str`** (`CC=3`, `nesting=1`, `lines=7`)
   - If `text.startswith("#")`, returns `""`. Otherwise strips `_INLINE_COMMENT_RE` and returns `.strip()`.

9. **`_parse_section_header(stripped: str) -> str | None`** (`CC=3`, `nesting=1`, `lines=6`)
   - Matches `_SECTION_RE`; returns `f"dotenv:{name}"` (or `"dotenv:root"` if `name` is empty) or `None`.

10. **`_parse_env_line(raw_line: str) -> tuple[str, str, bool] | None`** (`CC=4`, `nesting=1`, `lines=11`)
    - Matches `_ACTIVE_LINE_RE` -> `(key, raw_val, False)` or `_COMMENTED_LINE_RE` -> `(key, raw_val, True)`, else `None`.

11. **`_build_provider_fact(file_path: str, boundary: str, qualname: str, line_no: int, raw_line: str, parsed: tuple[str, str, bool], seen: dict[tuple[str, str, str], int]) -> dict`** (`CC=2`, `nesting=0`, `lines=17`)
    - Resolves `kind`, `ordinal` from `seen`, `parsed_val = split_dotenv_value(raw_val)`, `norm_snippet = schema_core.normalize_snippet(raw_line)`, and returns `schema_core.make_boundary_fact(...)`.
