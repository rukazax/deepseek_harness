# Hermes Ops — AGENTS

Global rules for Hermes/DSH operations. See `README.md` and the `hermes-ops`
skill for the full workflow.

- Task-first: `dshsys board add` before non-trivial work; artifact + gate to close.
- Decide: `cache find` -> `decide` with a per-task `--state-file`;
  `needs_human` = ask owner; record decision id in a board comment; infra ->
  `x1o-note`.
- Evidence: every result needs a file/URL/log and `artefact add`; reconcile board
  with git/status, tests/build, artifacts, and `dshsys report --verbose`.
- Diary/memory: append `docs/dev-diary/YYYY-MM-DD.md` (fact/finding/decision/
  verification/next); `MEMORY.md` only durable facts, no secrets/task logs.
- GitHub: project docs -> project repo; plugins/rules/settings/CLI ->
  `rukazax/deepseek_harness`. PAT from KeePass only; commit own paths, no
  force-push, prove write with push.
- Hermes no core: `/root/.hermes/hermes-agent` read-only; own config/skills/
  plugins/MCP/locales/cron under `/root/.hermes` or `/opt/x1o-hermes-mcp`;
  run `x1o-hermes-core-check` after updates.
- ZVNO: D-0117 hybrid stack B (Go/TS/Kotlin + Rust hot paths); Blood is an
  isolated-module pilot per §62, not the whole server/UI until 1.0/audit.
  Roadmap: `docs/roadmap/zvno-production-roadmap.md` in `rukazax/ZVNO`.
- Pitfalls: `needs_human` is not permission; no double JEV payment; no closing
  without artifact/gate; no secrets/PII/build outputs in commits; no parity
  claim from a skeleton/build; no core edits or force-push.