# Hermes Ops — global rules

Rules for Hermes/DSH operations, project planning, JEV decisions, artifacts,
diaries, memory, and GitHub publishing. This directory mirrors the `hermes-ops`
skill for the `rukazax/deepseek_harness` repository.

## Non-negotiables

- **Task-first:** create a board task before non-trivial work; attach an
  artifact and close only with a gate/evidence. Use
  `/opt/dsh-system/bin/dshsys.py board add/list/move/comment/assign/show/stats`.
- **Decide:** `cache find` -> `decide` with a per-task `--state-file`;
  `needs_human` means ask the owner, do not decide. Exceptions: explicit owner
  direction, emergency recovery (post-factum), no-alternative checks/reads,
  and security/ownership questions outside the task.
- **Record:** decision id in a board comment; infra changes via `x1o-note`;
  project docs/ADR in the repo. Never commit secrets/tokens/PII.
- **Verify/reconcile:** `dshsys report --verbose`; compare board with git
  status/log, build/test output, artifacts, dashboard. No "done" without evidence.
- **Diary/memory:** append `docs/dev-diary/YYYY-MM-DD.md` with fact -> finding
  -> decision -> verification -> next. `MEMORY.md` only durable facts.
- **GitHub:** project docs -> project repo; plugins/rules/settings/CLI ->
  `rukazax/deepseek_harness`. PAT from KeePass `GitHub PAT`; commit only own
  paths (no `git add -A`), no force-push, prove write with push.
- **Hermes no core:** `/root/.hermes/hermes-agent` read-only; own config/skills/
  plugins/MCP/locales/cron under `/root/.hermes` or `/opt/x1o-hermes-mcp`;
  run `x1o-hermes-core-check` after updates.

## ZVNO note

ZVNO decision D-0117: hybrid stack B (Go control plane, TypeScript web, Kotlin
Android if needed, Tauri/Rust desktop, Rust hot paths, Python/C++ ML); Blood is
an isolated-module pilot per rule §62, not the whole server/UI until 1.0/audit.
Roadmap: `docs/roadmap/zvno-production-roadmap.md` in `rukazax/ZVNO`.

## Pitfalls

- Treating `needs_human` as permission to decide.
- Paying JEV twice for the same state/question.
- Closing a task without an artifact/gate.
- Committing secrets, PII, `.bak`, build outputs, or unrelated files.
- Claiming full parity/success from a skeleton or build only.
- Editing Hermes core or force-pushing. If blocked, record and continue.