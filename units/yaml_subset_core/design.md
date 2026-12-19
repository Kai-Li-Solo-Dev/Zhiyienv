# Unit Design: `yaml_subset_core`

- **Module**: `zhiyienv/readers/yaml_subset_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re` only)
- **Dependencies**: `zhiyienv.core.schema_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API (`SPEC-YML-01`)
1. `detect_unsupported_yaml(content: str, file_path: str, scope_id: str = "yaml") -> list[dict]`
   - Tracks block scalars (`|`, `|-`, `|+`, `>`, `>-`, `>+`). Inside block scalars, ignores YAML punctuation (`{...}`, `&`, `*`, `---`) as literal text, but fails closed (`rule_id="yaml_unsupported_construct"`, `detail="block_scalar_export"`) if any body line contains `"export "`.
   - Outside block scalars, strips `${{...}}`, `${...}`, quoted strings, and unquoted `# ...` comments; fails closed on `---` (`multi_doc_separator`), `<<:` (`merge_key`), `&<name>` (`yaml_anchor`), `*<name>` (`yaml_alias`), `{`/`}` (`flow_mapping`), and nested flow sequences `[[...]]` (`nested_flow_sequence`).
   - Emits `schema_core.make_blind_spot(rule_id="yaml_unsupported_construct", scope_id=scope_id, file_path=file_path, enclosing_qualname=scope_id, line=line_no, norm_snippet=schema_core.normalize_snippet(raw_line), detail=detail, ordinal=ordinal)`.
2. `parse_yaml_subset(content: str, file_path: str, scope_id: str = "yaml") -> dict`
   - Calls `detect_unsupported_yaml` first; if any blind spots found, returns `{"data": {}, "line_map": {}, "blind_spots": spots}`.
   - Supports indentation-based mappings, sequences (`- item`, `- key: val`), flat scalar flow sequences (`[main]`, `["3.12", "3.13"]`, `[]`), and block scalars (`|`, `|-`, `|+`, `>`, `>-`, `>+`).
   - Returns `{"data": data, "line_map": line_map, "blind_spots": []}`.
