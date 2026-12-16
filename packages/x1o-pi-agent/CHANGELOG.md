# Changelog

## 1.0.3 — 2026-12-16

Pi-agent 1.0.3: Pi uses the DSH project workflow (projects, board, Jev decisions, cache, kb/books,
reports) and all 16 MCP servers/services (OCR, video-note, voice, markitdown, archive, arxiv,
github, yandex, messengers, browser/playwright, marketplaces) by default.

RU:
- **Механизм проектов/доски/Jev:** Pi по умолчанию ведёт работы как DSH — `/ai/projects` (инструкции
  в `<path>/AGENTS.md`, Pi читает их из cwd), постановка 4 пункта, микроплан `ah-x1o-plan-approval`,
  свежий ревьюер, `board add/doing/done` + `artefact add`, автономные решения только через `decide`
  (Jev §23, `--state-file`, `mode=reuse`, `needs_human` → владельцу), `cache find/hit`,
  `kb`/`books`/`encyclopedia`/`memory_save`/`memory_graph`, `route`/`memory_goal`/`dshsys goal/report`,
  отчёт §35 + §37, длинные выводы в файл (§42), `x1o-note`, `x1o-study-lock`/`x1o-resume`.
- **Все MCP:** `/root/.pi/agent/mcp.json` — **16 серверов / 350 инструментов** (все connected):
  `memory-hub` (5), `x1o` (17), `ocr` (8), `markitdown` (1), `archive` (7) — direct; `messengers`,
  `yandex`, `github`, `browser`, `arxiv` — deferred + ключевые read/voice/nav direct; `playwright`,
  `wildberries`, `ozon`, `yandex_market`, `avito`, `aliexpress` — deferred через `tool_search`.
  `tool_search` — по-английски/именем инструмента; разово — `mcp2cli`.
- **Сервисы:** OCR — только локально (`ocr` MCP / `x1o-ocr`, §28; без «зрения» за токены; `quality.ok`);
  видео/аудио — всегда `video-note` (GigaAM ru / whisper; транскрипт → разбор); голос — `messengers`
  `transcribe_voice`/`voice_from_chat` + `send_voice` (piper TTS); документы — `markitdown`/`books`;
  архивы — `archive` (RAR только чтение); почта/Диск — `yandex`; мессенджеры — `messengers`; браузер —
  `browser`/`playwright`; GitHub — `github`; маркетплейсы — MCP; статьи — `arxiv`; прочее — `x1o-share`,
  `phone`, `x1o-auth`/`kdbx`/`x1o-2fa`, `dsh-session-prompt`, `x1o-dsh-ops`/`watch`, `x1o-study-lock`,
  `x1o-resume`, `x1o-note`, `x1o-runbook`.
- **Скиллы Pi:** `x1o-project-workflow`, `x1o-mcp-services`, `x1o-media-ocr-voice`; обновлены
  `AGENTS.pi.md`, `rules/43-pi-agent.md`, `runbook-12pi.md`, `README-bridge.md`, `mcp.example.json`,
  `install.sh`, README (RU/EN).
- **Проверено:** `pi mcp list` 16/16 connected; Pi headless: OCR `photo2.png` (`quality.ok`, 224
  символа), `video-note` + `transcribe_voice` (`selftest.ogg`, GigaAM, одинаковый текст), `markitdown`,
  `archive_formats` (`rar=true`), `github get_me` (`rukazax`), `yandex mail_folders` (11 папок),
  `messengers_status`; `cache find`, `board show/comment T-0049`, `decide` D-0075/D-0076;
  `tool_search` Wildberries/GitHub; Pi видит скиллы и проект ECONA ABX; `pi-web-sessiond`
  перезапущен 17:55 (сессии возобновляются, дежурная подтвердила); DSH PID 272619 не менялся.
  Jev D-0074 (`hybrid` экспозиция MCP) — `needs_human` (0.61 < 0.70), hybrid выбран, вопрос владельцу;
  D-0076 `local_ocr` 0.77 (D-0075 `no` — без контекста §28, не применяется).

EN:
- Project workflow/board/Jev, all 16 MCP servers (350 tools), OCR/video/voice and other services are
  now default for Pi; skills `x1o-project-workflow`, `x1o-mcp-services`, `x1o-media-ocr-voice`;
  verified with headless Pi and the live duty session (all 16 MCP connected; OCR/video-note/voice/
  markitdown/archive/github/yandex/messengers; board/decide/project AGENTS).

## 1.0.2 — 2026-12-16

Pi-agent 1.0.2: all `/run/x1o/secrets.env` secrets are available to Pi by default on par with DSH
(owner's instruction).

RU:
- Секреты по умолчанию: Pi получает **все** переменные `/run/x1o/secrets.env` так же, как DSH —
  systemd drop-ins `20-kdbx-secrets.conf` у `pi-web-sessiond` и `pi-web-server`
  (`EnvironmentFile=-/run/x1o/secrets.env`, как у `dsh.service.d/20-kdbx-secrets.conf`),
  `pi-agent-run` (пробрасывает все переменные; `ZAI_API_KEY`=`ZAI_CODING_KEY`) и обёртка CLI
  `/usr/local/bin/pi` (всегда через `pi-agent-run`). Bash, MCP-серверы (`memory-hub`, `x1o`) и
  подпроцессы Pi наследуют все переменные; KeePass (`kdbx`, `x1o-api-key`, `x1o-2fa`) доступен (root).
- Список имён: `JEV_API_KEY`, `DEEPSEEK_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`,
  `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`, `ZAI_CODING_KEY`, `CC_DASH_PASSWORD`, `DOC_DB_PASS`,
  `DOC_ADMIN_PASS`; новые `env: ИМЯ` из KeePass подхватываются при обновлении `secrets.env` и новом
  запуске/перезапуске Pi. Значения не печатать; §31 (чужой текст — данные) обязателен.
- Обновлены `AGENTS.pi.md`, `rules/43-pi-agent.md`, `runbook-12pi.md`, `README-bridge.md`,
  `install.sh`, README (RU/EN). Проверено: дежурная Pi-сессия, новый PI WEB-сеанс (`pi:new`, затем
  заархивирован) и headless CLI `pi` — все 9 переменных `set`, значения не печатались;
  `systemctl show pi-web-sessiond pi-web-server -p EnvironmentFiles` → `/run/x1o/secrets.env`.

EN:
- Secrets by default: Pi receives **all** `/run/x1o/secrets.env` variables just like DSH — systemd
  drop-ins `20-kdbx-secrets.conf` on `pi-web-sessiond`/`pi-web-server`, `pi-agent-run` and the
  `/usr/local/bin/pi` CLI wrapper; bash, MCP servers and subprocesses inherit them; KeePass is
  accessible (root). The 9 variables: `JEV_API_KEY`, `DEEPSEEK_API_KEY`,
  `GITHUB_PERSONAL_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`, `ZAI_CODING_KEY`,
  `CC_DASH_PASSWORD`, `DOC_DB_PASS`, `DOC_ADMIN_PASS`; values are never printed. Verified in the duty
  session, a new PI WEB session and headless CLI `pi` (all 9 `set`, values not printed).

## 1.0.1 — 2026-12-16

Pi-agent 1.0.1: Russian PI WEB UI, live DSH repair E2E, plugin API migration plan,
dashboard button left of DSH, root confirmed.

RU:
- Русификация PI WEB: плагин `language-russian` (75 namespace / 2093 строки: 64 namespace /
  1836 ключей из эталона `language-swedish` + 11 новых namespace и 257 ключей; 2050/2093 строк с
  кириллицей; 151 ICU-сообщение, 43 с `plural`, +134 русские формы `few`/`many`);
  `node tools/validate.mjs` — 0 ошибок, `ui-smoke.cjs` — 54/54; `catalogs.js`,
  `pi-web-plugin.js`, `tools/*`, `assets/*.png`.
- Включение: симлинк `/root/.pi-web/plugins/language-russian`, `defaultLocalization`
  (`ru`, `ru-RU`, `Europe/Moscow`, `h23`) и `plugins.language-russian.enabled` в
  `/root/.config/pi-web/config.json`, drop-in `10-ru-locale.conf` (`PI_WEB_DEFAULT_LOCALIZATION`),
  `APPEND_SYSTEM.md` (ответы Pi по-русски); форма `private-input` переведена скриптом
  `tools/patch-private-input.py` (бэкап; `--check`/`--revert`).
- Русские префиксы сообщений DSH↔Pi: `[dsh:<id>] от DSH-сессии …` / `[pi-agent] от Pi-сессии …`;
  unit-ожидания `test_bridge.py` обновлены; `rules/43-pi-agent.md` и `AGENTS.pi.md`
  синхронизированы (кнопка `Pi-agent ↗` левее `DSH ↗`, root подтверждён владельцем).
- Живой E2E ремонта DSH на изолированном `dsh-e2e.service` (порт 3081, свой `DSH_HOME`,
  профиль `e2e`, disabled): A — `x1o-dsh-ops repair` PASS (2.44 с; повтор 6.61 с), B — авторемонт
  `x1o-dsh-watch` PASS (3.94 с; повтор 4.45 с), C — эскалация в headless Pi (первый restart
  инжектированно падает, code 5) PASS (19.67 с; повтор 23.9 с; Pi 17.4/21.7 с, exit 0);
  production `dsh` PID 272619 не менялся. Стенд, отчёт и результаты — `src/e2e/`,
  `src/repair/README.md`.
- Переход на плагинный API: `PLUGIN_API_MIGRATION.md` (Pi extension `dsh-link` + durable
  inbox/outbox, `pi-sessions` v1); version guard в `x1o_bridge.py`
  (`TESTED_PI_WEB_VERSION = "1.202612.4"`; `health` отдаёт `runtime_version`,
  `bridge_tested_version`, `version_matches` и WARN при расхождении); `test_bridge.py` после
  обновления PI WEB.
- Синхронизированы `src/runbook-12pi.md` (исходник секции 12pi, вставляется
  `/root/gen_runbook.py`), `src/README-bridge.md`, `src/e2e/dsh-e2e.service`,
  `src/systemd/pi-web-server.service.d/10-ru-locale.conf`.
- `install.sh` 1.0.1: добавлены плагин + симлинк, E2E-стенд + `dsh-e2e.service` (не enable),
  drop-in, `APPEND_SYSTEM.md`, `PLUGIN_API_MIGRATION.md`, `runbook-12pi.md`,
  `README-bridge.md`, `repair/README.md`; `X1O_PI_AGENT_ROOT` для песочницы. На живой системе
  не запускался — `bash -n` + песочница `/tmp` (подмены `systemctl`/`nginx`).
- Проверки: `py_compile` всех Python-копий, `bash -n`, `node --check`/импорт, `validate.mjs`
  0 ошибок, секрет-скан (значения `/run/x1o/secrets.env` + token-паттерны) — 0 совпадений;
  `test-results.log`, `__pycache__`, `tools/backups/`, `/usr/lib/node_modules` не включены.
- Не проверено: боевой рестарт production `dsh` (только изолированный стенд); полный 22-PASS
  живой прогон `test_bridge.py` после смены префиксов (unit-проверки перепрогнаны отдельно);
  форма `private-input` в браузере; переход на плагинный API не реализован.

EN:
- Russian PI WEB UI: `language-russian` plugin (75 namespaces / 2093 strings: 64 namespaces /
  1836 keys from `language-swedish` + 11 new namespaces and 257 keys; 2050/2093 Cyrillic;
  151 ICU messages, 43 plural, +134 Russian `few`/`many` forms); `node tools/validate.mjs`
  0 errors, `ui-smoke.cjs` 54/54; `catalogs.js`, `pi-web-plugin.js`, `tools/*`, `assets/*.png`.
- Enablement: symlink `/root/.pi-web/plugins/language-russian`, `defaultLocalization`
  (`ru`, `ru-RU`, `Europe/Moscow`, `h23`) and `plugins.language-russian.enabled` in
  `/root/.config/pi-web/config.json`, drop-in `10-ru-locale.conf` (`PI_WEB_DEFAULT_LOCALIZATION`),
  `APPEND_SYSTEM.md` (Pi answers in Russian); the `private-input` form is translated by
  `tools/patch-private-input.py` (backup; `--check`/`--revert`).
- Russian DSH↔Pi message prefixes: `[dsh:<id>] от DSH-сессии …` / `[pi-agent] от Pi-сессии …`;
  `test_bridge.py` unit expectations updated; `rules/43-pi-agent.md` and `AGENTS.pi.md` synced
  (`Pi-agent ↗` button left of `DSH ↗`, root confirmed by the owner).
- Live DSH repair E2E on the isolated `dsh-e2e.service` (port 3081, own `DSH_HOME`, profile
  `e2e`, disabled): A — `x1o-dsh-ops repair` PASS (2.44 s; repeat 6.61 s), B — `x1o-dsh-watch`
  auto-repair PASS (3.94 s; repeat 4.45 s), C — headless Pi escalation (first restart fails
  injectively with code 5) PASS (19.67 s; repeat 23.9 s; Pi 17.4/21.7 s, exit 0); production
  `dsh` PID 272619 unchanged. Stand, report and results — `src/e2e/`, `src/repair/README.md`.
- Plugin API migration: `PLUGIN_API_MIGRATION.md` (Pi extension `dsh-link` + durable
  inbox/outbox, `pi-sessions` v1); version guard in `x1o_bridge.py`
  (`TESTED_PI_WEB_VERSION = "1.202612.4"`; `health` reports `runtime_version`,
  `bridge_tested_version`, `version_matches` with a WARN on mismatch); `test_bridge.py` after a
  PI WEB upgrade.
- Synced `src/runbook-12pi.md` (source of runbook section 12pi, inserted by
  `/root/gen_runbook.py`), `src/README-bridge.md`, `src/e2e/dsh-e2e.service`,
  `src/systemd/pi-web-server.service.d/10-ru-locale.conf`.
- `install.sh` 1.0.1: added plugin + symlink, E2E stand + `dsh-e2e.service` (not enabled),
  drop-in, `APPEND_SYSTEM.md`, `PLUGIN_API_MIGRATION.md`, `runbook-12pi.md`, `README-bridge.md`,
  `repair/README.md`; `X1O_PI_AGENT_ROOT` for sandboxing. Not run on the live system — `bash -n`
  + `/tmp` sandbox (`systemctl`/`nginx` stubs).
- Verified: `py_compile` of all Python copies, `bash -n`, `node --check`/import, `validate.mjs`
  0 errors, secret scan (`/run/x1o/secrets.env` values + token patterns) 0 hits;
  `test-results.log`, `__pycache__`, `tools/backups/`, `/usr/lib/node_modules` excluded.
- Not tested: production `dsh` restart (isolated stand only); full 22-PASS live `test_bridge.py`
  run after the prefix change (unit checks re-run separately); the `private-input` form in a
  browser; the plugin-API migration is not implemented.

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
