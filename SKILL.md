# Zhiyienv v1.0 — AI Operating Contract (`SKILL.md`)

1. **Read Top-Level Packs First**: Start with `zhiyienv check <repo> --json` (or `zhiyienv packs <repo> --json`). Every Domain Type pack (`boundary_consumers`, `boundary_providers`, `boundary_blind_spots`, `boundary_coverage`) is bounded `<= 4 KB`.
2. **Drill Up on Demand**: Use `zhiyienv get <type> <repo> --filter key=val --json` and `zhiyienv search <query> <repo> --json` before opening raw files.
3. **Runtime Evidence (`Zhiyiline`)**: Ingest runtime `env_reads` via `zhiyienv ingest <bundle.json> <repo> --json`. Runtime traces attach `runtime_evidence[]` to matching static blind spots **without auto-clearing** them.
4. **Cite Every Claim**: Reference facts strictly as `[type:fact_id]` and verify reports with `zhiyienv verify-report <report.md> <repo> --json` (exit `0` = verified, exit `1` = ungrounded citation).
5. **Never Self-Approve**: AI MUST NEVER edit `.zhiyienv/**` or `zhiyienv.toml` directly. Only a human may record or revoke decisions via interactive TTY `zhiyienv decide <fact_id> <repo> --status <status> --reason <reason>` (or `--revoke`).
6. **Exit Codes**: `0` clean, `1` blocking drift / blind spot / stale decision, `2` usage / config / legacy-file / non-TTY error, `3` corrupted ledger / coverage error. All exit codes emit valid `FactEnvelope` JSON under `--json`.
