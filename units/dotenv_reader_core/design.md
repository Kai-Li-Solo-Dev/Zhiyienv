# Unit Design: `dotenv_reader_core`

- **Module Path**: `zhiyienv/readers/dotenv_reader_core.py`
- **Layer**: Layer 1 (Zero I/O, Pure Python 3.11+ stdlib `re`)
- **Dependencies**: `schema_core` (`normalize_snippet`, `make_consumer`, `make_provider`)
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Scope & Rules (`SPEC-ENV-01`)
- `scope_id = f"dotenv:{file_path}"`, `enclosing_qualname = "<dotenv>"`, `origin = "static"`.
- `_classify_dotenv_role(file_path)`: `"template"` for `.example`/`.sample`/`.template`; `"dev_override"` when any suffix segment after `.env` is in `{"local", "dev", "development", "test", "testing"}`; `"default"` otherwise.
- Parses `KEY=value` and `export KEY=value`, single/double quotes, inline `#` comments outside quotes. Empty value -> `default=None`.
- Emits `make_provider(..., kind="dotenv_assignment", metadata={"dotenv_role": role, "quote_style": quote_style})`.
- For non-single-quoted values, extracts `${OTHER}` / `${OTHER:-default}` / `${OTHER-default}` and emits `make_consumer(..., kind="dotenv_substitution", had_default=(op in {":-", "-"}), default=sub_default if (had_default and sub_default != "") else None, metadata={"dotenv_role": role, "target_key": key})`.
- Returns `{"consumers": consumers, "providers": providers, "launch_edges": [], "blind_spots": []}`.
