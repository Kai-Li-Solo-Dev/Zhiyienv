# Design: `yaml_subset_core`

- **Target Module**: `zhiyienv/readers/yaml_subset_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib: `re`)
- **Upstream Imports**: `from zhiyienv.core import schema_core`
- **Complexity Budget**: Every function `CC <= 6`, `nesting <= 3`, `lines <= 25`; module `<= 350` lines.

## Key Rules
1. **Flat scalar flow sequences** (`branches: [main]`, `python-version: ["3.12", "3.13"]`, `empty: []`): parsed into Python `list[str]` with **ZERO** blind spots! Nested/malformed `[...]` (containing `{` or `[` inside `[...]`) emits `unsupported YAML flow sequence '[...]' at line {line_no}`.
2. **Block scalars** (`|`, `|-`, `|+`, `>`, `>-`, `>+`): `_consume_block_scalar` consumes all indented body lines (`indent > header_indent` + blank lines) into a multiline `str` value in `data` and skips those lines in both `detect_unsupported_yaml` and `_tokenize_lines` so shell/script lines never trigger false `invalid YAML indentation` errors. Emits ONE `unsupported block scalar script construct at line {line_no}` ONLY when the body contains `"export "`.
3. Still fails closed on anchors `&`, aliases `*`, merge keys `<<:`, flow mappings `{...}` (excluding `${...}` / `${{...}}`), and multi-doc `---`.
