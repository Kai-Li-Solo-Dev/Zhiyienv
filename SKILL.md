# Zhiyienv v2.0 — AI Operating Contract (`SKILL.md`)

1. **Read-Only Check**: Run `zhiyienv check [repo] --json` (or `zhiyienv inventory [repo] --json`). Zero files are written to the target repo.
2. **Runtime Trace (`Zhiyiline`)**: Pass `--trace <bundle.json>` to `zhiyienv check` for stateless runtime evidence attachment. Runtime traces attach `runtime_evidence[]` to matching static blind spots **without auto-clearing** them.
3. **Never Self-Approve**: AI MUST NEVER edit `.zhiyienv/decisions.json` or `zhiyienv.toml`. Only a human records or revokes decisions via interactive TTY `zhiyienv decide <fact_id> [repo] --status <status> --reason <reason>` (or `--revoke`).
4. **Exit Codes**: `0` clean, `1` blocking drift / blind spot / stale decision, `2` usage / config / legacy-file / non-TTY error, `3` corrupted ledger / coverage error. Every exit code emits canonical `Zhiyi` `FactEnvelope` JSON under `--json`.
