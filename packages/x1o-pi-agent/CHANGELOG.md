# Changelog

## 1.0.0 — 2026-12-16

First publication of the x1o Pi-agent toolkit (`@local/x1o-pi-agent`).

RU:
- Пакет `packages/x1o-pi-agent`: Pi coding agent 1.10.0 + PI WEB 1.202612.4 за парольным шлюзом
  (`https://x1o.ru/pi/`, nginx `pi-location.conf`, апстрим `127.0.0.1:8504`), systemd-юниты
  `pi-web-sessiond`/`pi-web-server`.
- Общая память и знания: MCP `memory-hub` (`memory_search/source/save/goal/stats`) и `x1o`
  (17 tools: `agent_*`, `memory_*`, `kb`, `books`, `encyclopedia`, `cache`, `board`,
  `sessions_search`, `dsh_health`, `dsh_ops`); для DSH — бандл `cordis.patch.yml` со строкой
  `mcp-x1o` (только MCP, без JS-кода; подхватывается HMR).
- Двусторонняя связь DSH ↔ Pi: `x1o_bridge.py` + `agent-link` (`list`, `send`, `result`,
  `search-sessions`, `health`; адреса `dsh:`/`pi:`/`*:last`/`pi:new`), `pendingInput` не
  подтверждается, cookie DSH — только в памяти.
- Автономный ремонт DSH: `x1o-dsh-ops` (allowlist: `status`, `diagnose`, `logs`, `restart`,
  `guard`, `profile-fix`, `repair`; лимит 3/час, `load1<8`, RAM>600 МБ, маскирование секретов) и
  `x1o-dsh-watch` + `x1o-dsh-watch.timer` (каждые 2 мин; 2 пробы на HTTP-сбой, headless Pi с
  timeout 300 с, Telegram только на переходах состояния). Скилл `x1o-dsh-repair`.
- Установка: `install.sh` (dry-run по умолчанию, `--apply`, бэкап в
  `/root/x1o/backups/x1o-pi-agent-<ts>/`; npm-пакеты, профиль DSH, runbook, дашборд и секреты не
  трогает); примеры конфигов `pi-web-config`, `pi-settings`, `mcp` без секретов.
- Проверено: `test_bridge.py` — 22 PASS, 0 WARN/FAIL/UNVERIFIED; MCP — 17 tools, 19 вызовов;
  ремонт — моки 38/38 + 23/23, `--dry-run` и `status` на живом DSH; `nginx -t` чисто;
  `py_compile`/`bash -n`; секрет-скан по значениям `/run/x1o/secrets.env` — 0 совпадений.
- Не проверено вживую: реальный `restart`/`repair` DSH и реальный вызов Pi-агента по инциденту
  (только моки/dry-run), ветка `pendingInput`, вход в `/pi/` через шлюз в браузере (за
  владельцем); `test-results.log` и `__pycache__` намеренно не включены.

EN:
- Package `packages/x1o-pi-agent`: Pi coding agent 1.10.0 + PI WEB 1.202612.4 behind the password
  gate (`https://x1o.ru/pi/`, nginx `pi-location.conf`, upstream `127.0.0.1:8504`), systemd units
  `pi-web-sessiond`/`pi-web-server`.
- Shared memory and knowledge: MCP `memory-hub` (`memory_search/source/save/goal/stats`) and `x1o`
  (17 tools: `agent_*`, `memory_*`, `kb`, `books`, `encyclopedia`, `cache`, `board`,
  `sessions_search`, `dsh_health`, `dsh_ops`); for DSH — the `cordis.patch.yml` bundle with the
  `mcp-x1o` row (MCP only, no JS; hot-reloaded).
- Two-way DSH ↔ Pi link: `x1o_bridge.py` + `agent-link` (`list`, `send`, `result`,
  `search-sessions`, `health`; `dsh:`/`pi:`/`*:last`/`pi:new` targets), `pendingInput` is never
  auto-confirmed, DSH cookie stays in memory only.
- DSH self-healing: `x1o-dsh-ops` (allowlist: `status`, `diagnose`, `logs`, `restart`, `guard`,
  `profile-fix`, `repair`; 3/hour rate limit, `load1<8`, RAM>600 MB, secret masking) and
  `x1o-dsh-watch` + `x1o-dsh-watch.timer` (every 2 min; 2 probes before an HTTP-failure restart,
  headless Pi with a 300 s timeout, Telegram on state transitions only). Skill `x1o-dsh-repair`.
- Install: `install.sh` (dry-run by default, `--apply`, backup to
  `/root/x1o/backups/x1o-pi-agent-<ts>/`; never touches npm packages, the DSH profile, the runbook,
  the dashboard or secrets); example configs `pi-web-config`, `pi-settings`, `mcp` with no secrets.
- Verified: `test_bridge.py` — 22 PASS, 0 WARN/FAIL/UNVERIFIED; MCP — 17 tools, 19 calls; repair —
  38/38 + 23/23 mocks, `--dry-run` and `status` on live DSH; `nginx -t` clean; `py_compile`/`bash -n`;
  secret scan against `/run/x1o/secrets.env` values — 0 hits.
- Not tested live: a real DSH `restart`/`repair` and a real Pi-agent incident run (mocks/dry-run
  only), the `pendingInput` branch, the browser gate login to `/pi/` (owner's check); `test-results.log`
  and `__pycache__` are intentionally excluded.
