# Unit Spec: `yaml_subset_core`

- **Module Path**: `zhiyienv/readers/yaml_subset_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-YML-01 (Fail-Closed Unsupported YAML Construct Detector)**:
  - `detect_unsupported_yaml(content: str, file_path: str, contract_kind: str = "env_var", boundary: str = "app_runtime") -> list[dict]`:
    - Validate `isinstance(content, str)` and non-empty `file_path`, `contract_kind`, `boundary` (raise `ValueError` otherwise).
    - Skip indented body lines belonging to block scalars (`|`, `|-`, `|+`, `>`, `>-`, `>+`) when scanning YAML structure so shell/script bodies never trigger false YAML-construct blind spots.
    - Emit a `schema_core.make_blind_spot(..., rule_id="yaml_unsupported_construct", ...)` for each YAML line containing any unsupported construct:
      - YAML anchor `&<name>` or alias `*<name>` (outside quoted strings)
      - Merge key `<<:`
      - Flow mapping `{...}` (excluding `${VAR}` / `${{ expr }}` template interpolations inside scalar values)
      - Nested/non-scalar flow sequence containing `{` or `[` inside `[...]` (simple flat scalar flow sequences like `branches: [main]` or `python-version: ["3.12", "3.13"]` ARE supported and MUST NOT emit a blind spot!)
      - Multi-document separator `---` after the first non-comment/non-empty line
      - Block scalar header (`|` / `>` with optional chomp) ONLY when its indented body contains `export ` (dynamic shell env export).
    - Return list of `BlindSpot` dicts sorted by line number.

- **SPEC-YML-02 (Minimal Indentation-Based YAML Subset Parser)**:
  - `parse_yaml_subset(content: str, file_path: str, contract_kind: str = "env_var", boundary: str = "app_runtime") -> dict`:
    - Validate inputs (`isinstance(content, str)`, non-empty `file_path`).
    - Run `detect_unsupported_yaml(...)` first to collect `blind_spots`.
    - Parse indentation-based nested mappings (`key: value`, `key:` + indented child block), sequence items (`- value` or `- key: value` with indented continuation), **flat scalar flow sequences** (`[a, "b", 'c']` -> `list[str]`), and **block scalars** (`|`, `|-`, `|+`, `>`, `>-`, `>+` -> consume indented body lines into a single multiline `str` value without emitting false `invalid YAML indentation` errors!).
    - Strip UTF-8 BOM, inline `#` comments outside quotes, and matching outer single/double quotes on scalars.
    - Return `{"data": parsed_root_dict_or_list, "line_map": dict_of_dotted_path_to_line, "blind_spots": blind_spots}`.
    - Never crash on malformed indentation; if indentation is genuinely invalid outside block scalars, record a `yaml_unsupported_construct` blind spot and continue.
