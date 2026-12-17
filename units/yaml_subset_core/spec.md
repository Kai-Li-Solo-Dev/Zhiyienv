# Unit Spec: `yaml_subset_core`

- **Module Path**: `zhiyienv/readers/yaml_subset_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Requirements

- **SPEC-YML-01 (Fail-Closed YAML Subset Parser with Flat Flow Sequences & Block Scalars)**:
  - `detect_unsupported_yaml(content: str, file_path: str, scope_id: str = "yaml") -> list[dict]`
  - `parse_yaml_subset(content: str, file_path: str, scope_id: str = "yaml") -> dict`
  - Supports indentation-based mappings, sequences, flat scalar flow sequences (`[main]`, `["3.12", "3.13"]`, `[]`), and block scalars (`|`, `|-`, `|+`, `>`, `>-`, `>+`).
  - Fails closed (`yaml_unsupported_construct`) on anchors `&`, aliases `*`, merge keys `<<:`, flow mappings `{...}` (excluding `${...}`/`${{...}}`), nested flow sequences `[[...]]`, multi-doc `---`, and block scalars whose body contains `export `.
  - Returns `{"data": ..., "line_map": ..., "blind_spots": [...]}`.
