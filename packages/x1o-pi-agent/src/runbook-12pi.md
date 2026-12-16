## 12pi. Pi-agent (x1o.ru/pi): отдельный агент, память, связь с DSH, русификация и ремонт (16.12.2026)

**Статус:** работает. Правило для агентов — `/etc/x1o/rules/43-pi-agent.md`; правила Pi —
`/root/.pi/agent/AGENTS.md`; подробности API/тестов — `/opt/pi-agent/README.md`,
`/opt/pi-agent/repair/README.md`; русификация — `/opt/pi-agent/plugins/language-russian/README.md`;
живой E2E — `/opt/pi-agent/e2e/README.md`; переход на плагинный API —
`/opt/pi-agent/PLUGIN_API_MIGRATION.md`.

> Раздел вставляется генератором `/root/gen_runbook.py` из `/opt/pi-agent/runbook-12pi.md`
> (переживает пересборку runbook). После правок — `python3 /root/gen_runbook.py`.

### Состав и пути

| Компонент | Где / как |
|---|---|
| Pi coding agent 1.10.0 | `/usr/bin/pi` (npm `@earendil-works/pi-coding-agent`); docs `/usr/lib/node_modules/@earendil-works/pi-coding-agent/docs/` |
| PI WEB 1.202612.4 | `@jmfederico/pi-web`; `/usr/bin/pi-web`, `pi-web-sessiond`, `pi-web-server`; API `127.0.0.1:8504` |
| systemd | `pi-web-sessiond.service`, `pi-web-server.service` (root, `Restart=always`, `After/Wants` network-online + x1o-secrets, лимиты 1.5G/3G и 512M/1G, `TMPDIR=/var/tmp`); `x1o-dsh-watch.timer/.service` (каждые 2 мин); drop-in `pi-web-server.service.d/10-ru-locale.conf` (locale enforcement) |
| Обёртка env | `/usr/local/bin/pi-agent-run` — безопасно читает `/run/x1o/secrets.env` (без `source`), мапит `ZAI_API_KEY`=`ZAI_CODING_KEY`, ставит `HOME=/root`, `PI_CODING_AGENT_DIR=/root/.pi/agent`, `execvp` команды; `/usr/local/bin/pi` — обёртка для CLI `pi` (всегда через `pi-agent-run`); drop-ins `20-kdbx-secrets.conf` у `pi-web-sessiond`/`pi-web-server` (`EnvironmentFile=-/run/x1o/secrets.env`, как у DSH) |
| Конфиг Pi | `/root/.pi/agent/`: `AGENTS.md`, `APPEND_SYSTEM.md` (все диалоги по-русски: ответы, рассуждения,
  межагентные сообщения, подсессии), `settings.json` (default `deepseek/deepseek-flash`, thinking high, skills `/root/.dsh/skills` + `~/.pi/agent/skills`, packages PI WEB), `mcp.json` (`memory-hub`, `x1o`, direct, timeout 900), `skills/x1o-dsh-repair/`, `sessions/` |
| Конфиг PI WEB | `/root/.config/pi-web/config.json` (`installationName:"Pi-агент x1o.ru"`, `host 127.0.0.1`, `port 8504`, `hostAccess restricted: x1o.ru/127.0.0.1/localhost`, `pathAccess`, spawn/subsessions/sessionMessages/crossProjectSessionMessages=true, `defaultLocalization {ru, ru-RU, Europe/Moscow, h23}`, `plugins.language-russian.enabled:true`); данные `/root/.pi-web/` |
| Проекты PI WEB | `/root` («Pi-агент x1o.ru»), `/root/deepseek_harness` («DeepSeek Harness»), `/var/www/drupal` («Drupal x1o.ru»), `/opt/pi-agent` («Pi-агент (служебный)»); добавить/переименовать: `POST/PATCH /api/machines/local/projects` |
| Веб-маршрут | nginx `/etc/nginx/snippets/pi-location.conf` (include после `dsh-location.conf`): `location = /pi` → 308 `/pi/`; `location ^~ /pi/` → `include x1o-gate.inc`, `proxy_pass http://127.0.0.1:8504/`, WS Upgrade, `Host $http_host`, `Origin $http_origin`, `X-Forwarded-*`, буферизация off, таймауты 3600 с, `client_max_body_size 128m`. Из `sites-enabled` перенесён старый `x1o.ru.conf.bak-fix-…` в `/root/x1o/nginx-backups/`. |
| Кнопка дашборда | `/ai/` → `Pi-agent ↗` **левее** `DSH ↗` (порядок: … Обмен файлами → Pi-agent → DSH; 16.12.2026 по указанию владельца); `launchPi()` → `POST /ai/api/fix {id:"launch_pi"}` (start обоих юнитов + проверка `/api/pi-web/health`) и открытие `https://x1o.ru/pi/`; в `collect.py` — юниты `pi-web-*`, web-check `/pi/`, `fix_for` → `launch_pi`. Бэкапы: `/opt/dsh-system/dashboard/*.bak-pi-20261216-153232`, `view.py.bak-pi-order-*` |
| MCP Pi | `memory-hub` (5 tools) + `x1o` (17 tools); `pi mcp list` → connected, direct |
| MCP DSH | строка `mcp-x1o` в `/root/.dsh/profiles/web/cordis.patch.yml` (MCP client, serverName `x1o`, command `/usr/local/bin/x1o-agent-mcp`, `toolCallTimeoutMs 900000`); подхватилось HMR без перезапуска DSH (MainPID 272619, с 14:19:52). Бэкап профиля — `/root/x1o/backups/cordis.patch.yml.pre-pi-mcp-*` |
| Bridge | `/opt/pi-agent/x1o_bridge.py`, `/usr/local/bin/agent-link`, `/usr/local/bin/x1o-agent-mcp`; состояние `/var/lib/x1o-bridge/state.json`; README `/opt/pi-agent/README.md`; тесты `/opt/pi-agent/test_bridge.py`, лог `/opt/pi-agent/test-results.log` (22 PASS) |
| Русификация | плагин `/opt/pi-agent/plugins/language-russian/` (симлинк `/root/.pi-web/plugins/language-russian`), 75 namespace / 2093 строки, `tools/*`, `assets/*.png`; `patch-private-input.py`; `APPEND_SYSTEM.md` |
| Ремонт | `/usr/local/sbin/x1o-dsh-ops` (status/diagnose/logs/restart/guard/profile-fix/repair; лог `/var/log/x1o-dsh-ops.log`, состояние `/var/lib/x1o-dsh-ops/`, lock `/var/lock/x1o-dsh-ops.lock`); `/usr/local/sbin/x1o-dsh-watch` (+ `--dry-run`; лог `/var/log/pi-agent/dsh-watch.log`, состояние `/var/lib/x1o-dsh-watch/state.json`, Pi-логи `/var/log/pi-agent/dsh-watch-pi-*.log`, lock `/var/lock/x1o-dsh-watch.lock`); skill `/root/.pi/agent/skills/x1o-dsh-repair/SKILL.md`; `/opt/pi-agent/repair/README.md` |
| Живой E2E ремонта | изолированный реальный DSH `dsh-e2e.service` (порт 3081, `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, профиль `e2e`; **disabled**); `/opt/pi-agent/e2e/` (`run_e2e.py`, `README.md`, `E2E-REPORT.md`, `results-*.json`); логи `/var/log/pi-agent/e2e/`; production `dsh` не перезапускался (PID 272619 не менялся) |
| Переход на плагинный API | `/opt/pi-agent/PLUGIN_API_MIGRATION.md`; версия в `TESTED_PI_WEB_VERSION = 1.202612.4`; `agent-link health` предупреждает при расхождении `runtime_version` |
| Логи | `journalctl -u pi-web-sessiond -u pi-web-server -u x1o-dsh-watch`; `/var/log/pi-agent/` (старые ручные логи `web.log`/`sessiond.log` — можно игнорировать) |

### Доступ и безопасность

- `/pi/` — только через `x1o-gate`; апстрим слушает только `127.0.0.1:8504`; PI WEB проверяет Host/Origin
  (`Host: x1o.ru` → 200, чужой Host → 403). Проверено: `/pi` 308 → `/pi/` 302 → `/_auth/login?next=/pi/`;
  `/dsh/` 302, `/ai/` 302, `/` 200; `nginx -t` без warning'ов. Вход паролем в браузере — за владельцем
  (программно пароль шлюза не проверялся).
- Pi и PI WEB работают от **root** (как DSH) — нужен доступ к `/root/.dsh` (память/сессии), правка/ремонт
  сервера. **16.12.2026 владелец подтвердил: root оставляем**; риск снижается шлюзом, loopback и §31.
  Owner-cookie DSH в Pi не передаётся: bridge/CLI сам получает его из journal и держит в памяти; Pi
  получает только узкие `agent_*`/`dsh_*` tools.
- **Секреты доступны Pi по умолчанию наравне с DSH (16.12.2026, указание владельца).** Все переменные
  `/run/x1o/secrets.env` попадают в окружение Pi: systemd drop-in
  `pi-web-sessiond.service.d/20-kdbx-secrets.conf` и `pi-web-server.service.d/20-kdbx-secrets.conf`
  (`EnvironmentFile=-/run/x1o/secrets.env`, как у `dsh.service.d/20-kdbx-secrets.conf`),
  `/usr/local/bin/pi-agent-run` (читает все переменные, `ZAI_API_KEY`=`ZAI_CODING_KEY`) и обёртка
  `/usr/local/bin/pi` для CLI. Сейчас это `JEV_API_KEY`, `DEEPSEEK_API_KEY`,
  `GITHUB_PERSONAL_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`, `ZAI_CODING_KEY`,
  `CC_DASH_PASSWORD`, `DOC_DB_PASS`, `DOC_ADMIN_PASS`; новые `env: ИМЯ` из KeePass появляются
  автоматически после обновления `secrets.env` и нового запуска/перезапуска Pi. Pi bash, MCP-серверы
  (`memory-hub`, `x1o`) и подпроцессы наследуют все переменные; KeePass (`kdbx`, `x1o-api-key`,
  `x1o-2fa`, мастер-пароль `/root/.x1o/kdbx-pass`) тоже доступен (root). **Значения не печатать**;
  доступ к секретам + root + prompt injection — следовать §31. Проверено: дежурная сессия, новый
  PI WEB-сеанс (`pi:new`, затем заархивирован) и headless CLI `pi` — все 9 переменных `set`;
  `systemctl show pi-web-sessiond pi-web-server -p EnvironmentFiles` показывает `secrets.env`.
- PI WEB single-tenant, не sandbox; API `/api/machines/local/sessions…` — внутренний, привязан к версии
  `1.202612.4`. При обновлении PI WEB — см. `PLUGIN_API_MIGRATION.md` и `agent-link health` (WARN при
  смене `runtime_version`), затем `/opt/pi-agent/test_bridge.py`.

### Модели

- DeepSeek official: `deepseek/deepseek-flash` (default), `deepseek/deepseek-v4-pro` (`DEEPSEEK_API_KEY`).
  Проверено: CLI `PONG`, PI WEB `PONG`.
- Z.ai: `zai/glm-5.3`, `zai/glm-5.4`, `zai/glm-5.3-flash` и др. (`ZAI_API_KEY` = `ZAI_CODING_KEY` через
  wrapper; `ZAI_API_KEY` в secrets исчерпан — 429/1113). Проверено: CLI `PONG`, PI WEB `ZAI_OK`.
- **Не подключены:** `deepseek-web` (веб-канал DSH — адаптер к chat.deepseek.com, не OpenAI API;
  нужен отдельный мост/провайдер) и `autorouter` (маршрутизатор DSH). Для ремонта DSH Pi использует
  API-провайдеры (работают без DSH). Это честный пробел относительно «тех же провайдеров».

### Русификация PI WEB и Pi (16.12.2026)

- **Языковой плагин** `/opt/pi-agent/plugins/language-russian/` (browser-only, по образцу
  `language-swedish`): `package.json`, `pi-web-plugin.js` (`apiVersion 5`, `locale:"ru"`),
  `catalogs.js` — **75 namespaces / 2093 строки** (64 namespace из `language-swedish` + 11
  отсутствовавших: 8 core — `core.settingsConfigUpdate`, `core.settingsFileIconTheme`,
  `core.activityBadge`, `core.conversationSyncNotice`, `core.listReorder`, `core.notices`,
  `core.settingsRestart`, `core.transcript-renderer`; 3 plugin — `plugin:mcp-manager:panel`,
  `plugin:pi-web.audio:preview`, `plugin:scheduled-tasks:dashboard`; плюс 17 доп. ключей в
  существующих namespace). Валидация `tools/validate.mjs`: 2093 сообщения / 3607 ICU-прогонов,
  `errors: 0`; 97.95% строк с кириллицей; «латиница» — только технические имена/клавиши/плейсхолдеры.
  Скрипты: `tools/translate.py` (DeepSeek `deepseek-flash`, батчи 80, 4 потока; Z.ai — резерв),
  `tools/extract-extra.mjs`, `tools/icu-check.mjs`, `tools/validate.mjs`, `tools/ui-smoke.cjs`;
  скриншоты — `assets/{ui-ru,mcp-ru,settings-general-ru,settings-plugins-ru}.png`.
- **Включение:** симлинк `/root/.pi-web/plugins/language-russian`; конфиг PI WEB (см. выше);
  enforcement `PI_WEB_DEFAULT_LOCALIZATION='{"language":"ru","formatLocale":"ru-RU","timeZone":"Europe/Moscow","hourCycle":"h23"}'`
  в drop-in `/etc/systemd/system/pi-web-server.service.d/10-ru-locale.conf` (`enforcedSettings` в
  `/api/config` подтверждает; поля языка в Settings заблокированы — ожидаемо). `pi-web-server`
  перезапущен (gateway; `pi-web-sessiond` не перезапускался).
- **Проекты PI WEB** переименованы: `/root` → «Pi-агент x1o.ru», `/opt/pi-agent` → «Pi-агент
  (служебный)». MCP-панель (`mcp-manager`) переведена: «Выберите, какие серверы MCP включить…»,
  «Обновить», «Машина», «Добавить или изменить серверы», «Копировать инструкцию» и т.д.
- **Ответы Pi по-русски:** `/root/.pi/agent/APPEND_SYSTEM.md` (отвечать по-русски, технические
  имена/команды/пути/код не переводить; формат отчётов как в AGENTS; проверено headless-ответом).
- **`private-input`** (форма запроса секрета; строки зашиты в пакет без localization) переведена
  скриптом `tools/patch-private-input.py` (30 строк; бэкап `tools/backups/pi-web-plugin.private-input.orig.js`,
  `--check`/`--revert`); **после обновления PI WEB запустить скрипт повторно**. `ui-smoke` — 54/54;
  сама форма в браузере не проверялась (появляется только при запросе секрета агентом).
- **Префиксы межагентных сообщений** в мосте переведены на русский: `[dsh:<id>] от DSH-сессии …`,
  `[pi-agent] от Pi-сессии …` (маркеры `[dsh:…]`/`[pi-agent]`/`[pi:…]` сохранены).
- **Что осталось английским:** технические имена/клавиши/сырые значения (`bundled`, `config`, `MCP`,
  `Git`, `Relays`, `Tab`, `Escape`, `Backspace`, `Home/End/Delete`, `Meta B/F`, `Ctrl+…`), имена
  проектов/сессий/моделей/провайдеров, контент переписки, вывод инструментов/команд и stderr-диагностика
  (`session-naming` «Automatic naming failed…» — лог, не UI), технические имена в MCP-инструкции.
  Полный список — в README плагина.

### Механизм проектов, доска/Jev, все MCP и медиа-сервисы (16.12.2026, указание владельца)

- **Pi = тот же механизм ведения проектов, что DSH, по умолчанию.** Проекты — `/ai/projects`
  (инструкции в `<path>/AGENTS.md` между `<!-- x1o-project:BEGIN ... -->`/`END`, блок не править
  вручную; Pi читает `AGENTS.md` из cwd — проверено на `/var/www/drupal` → ECONA ABX). Цикл:
  постановка 4 пункта → (новая идея) исследование / (доработка) микроплан `ah-x1o-plan-approval` →
  свежий ревьюер → `board add`/`doing`/`done` + `artefact add` → автономные решения только `decide`
  (Jev §23, `--state-file /var/lib/dsh-system/decisions-state/T-xxxx-<тема>.json`; `mode=reuse` при
  повторе; `needs_human` = спросить владельца, не блокировать) → `cache find/hit` → `kb`/`books`/
  `encyclopedia`/`memory_save`/`memory_graph` (единая память §45) → `route`/`memory_goal`/
  `dshsys goal/report` → отчёт §35 + §37 → `x1o-note`; длинные выводы в файл (§42); тяжёлое —
  `x1o-study-lock`/`x1o-resume`. Рабочие инструкции Pi: скиллы `/root/.pi/agent/skills/`
  `x1o-project-workflow`, `x1o-mcp-services`, `x1o-media-ocr-voice`; обновлён
  `/root/.pi/agent/AGENTS.md` (разделы «Все MCP и сервисы», «Проекты и ведение работ»).
- **Все MCP — в Pi по умолчанию:** `/root/.pi/agent/mcp.json` — **16 серверов, 350 инструментов**
  (`pi mcp list`: все connected): `memory-hub` (5), `x1o` (17), `ocr` (8), `markitdown` (1),
  `archive` (7) — `direct`; `messengers`, `yandex`, `github`, `browser`, `arxiv` — `deferred` +
  ключевые read/voice/nav-инструменты `direct`; `playwright`, `wildberries`, `ozon`,
  `yandex_market`, `avito`, `aliexpress` — `deferred` (через `tool_search`/codemode). Это все MCP
  DSH (15) + `memory-hub`; `aps` не настроен (пример, сервис отключён). `tool_search` — до вывода
  «инструмента нет»; запрос лучше по-английски/именем (`ocr image`, `archive extract`,
  `wildberries wb_search`, `github issues`); русская фраза может не найтись. Разово — `mcp2cli`.
  Бэкап старого конфига — `/root/x1o/backups/mcp.json.pre-allmcp-*` и `…pre-hybrid-*`.
  Экспозиция — hybrid по Jev **D-0074** (`needs_human`, hybrid 0.61 < 0.70; выбран hybrid —
  подтвердить у владельца); **D-0076** `local_ocr` 0.77 (правило §28; **D-0075** `no` был задан без
  контекста §28 — не применяется); `board comment T-0049` записан.
- **Текст/видео/голос:** OCR — только локально (`ocr` MCP / `x1o-ocr`, §28; без «зрения» за токены;
  `quality.ok`); видео/аудио — всегда `video-note` (GigaAM ru / whisper; транскрипт — вход, дальше
  разбор; `/var/lib/video-notes` не чистить); голос — `messengers` `transcribe_voice`/`voice_from_chat`
  (STT) и `send_voice` (piper TTS); документы — `markitdown`/`books`; архивы — `archive` (RAR только
  чтение, §24); ссылки из переписок — исходные данные (`rules-links-video.md`).
- **Проверено (16.12.2026):** `pi mcp list` — 16/16 connected; Pi headless: `ocr_status`/`ocr_image`
  на `/var/lib/ocr-mcp/test/photo2.png` (`quality.ok`, 224 символа, кириллица 0.856), `video-note` +
  `transcribe_voice` на `selftest.ogg` (GigaAM, одинаковый текст), `markitdown` (правило 23 → MD),
  `archive_formats` (`rar=true`, 9 контейнеров), `github get_me` (`rukazax`), `yandex mail_folders`
  (11 папок), `messengers_status` (Telegram logged, WA/MAX нет), `cache find`, `board show/comment
  T-0049`, `decide` (D-0075/D-0076), `tool_search` (Wildberries/GitHub); Pi видит 5 скиллов `x1o-*`
  и проект ECONA ABX. `pi-web-sessiond` перезапущен 17:55 (сессии возобновляются; дежурная
  `01a27ee7-9f13-7052-b40d-cce92d1e2d18` подтвердила новые скиллы/MCP/AGENTS); `pi-web-server`
  перезапускался 17:08; `dsh` PID 272619 не менялся. CSP/иные правила не менялись.
- **Ограничения:** `messengers` — Telegram залогинен, WhatsApp/MAX могут быть `logged:false`;
  `yandex` — чтение/диагностика почты, отправки письма нет; `github` — свои пути, без секретов и
  force-push; `tool_search` индексирует англоязычные описания; `playwright` (headless) и `browser`
  (видимый Chrome :98) — разные профили; `video-note` без диаризации; рукописный OCR ниже по точности.

### Память и знания

- Pi: `memory-hub` MCP (search/source/save/goal/stats) + `x1o` MCP (graph/style/analyze/saved/routines/stats,
  kb, books, encyclopedia, cache, board, sessions_search, dsh_health, dsh_ops, agent_*).
- DSH: те же 17 `mcp__x1o__*` tools (плюс родные memory_* и др.); профиль DSH теперь даёт доступ к `kb`/`books`/
  `encyclopedia`/`cache`/`board`/графу/стилю и к сессиям Pi.
- Схема §12/13/27/37/38 — в `/root/.pi/agent/AGENTS.md`: `cache find` → `memory_search`/`kb find`/`books find`
  → работа → `kb add --source`/`books add`/`memory_save` → раздел «Результаты исследования и самообучения» →
  `board`/`decide`/`x1o-note`.
- Особенности: `memory_save` через MCP зеркалит только БД (не Obsidian); автоингест LightRAG из ctxdb не
  догоняет (курсор `last_id`; новый курсор не чинили) — граф обновлять явно (`kb add`/`books add`/`POST /insert`);
  `kb add/supersede` без source отклоняются; мутации `board`/`cache hit` — через CLI/MCP.

### Связь DSH ↔ Pi (проверено)

```bash
agent-link list --json                       # DSH 42, Pi 1 (архивные Pi скрыты)
agent-link health                           # DSH 401/active, PI WEB 200 + runtime/version_matches
agent-link send --to pi:<id> --text "…" --wait --timeout 180
agent-link send --to pi:new --cwd /root --text "…" --wait
agent-link send --to dsh:<id> --text "…" --wait --timeout 180
agent-link result --to dsh:last --wait
agent-link search-sessions "PONG4" --scope dsh --limit 5
```

- Из DSH: `mcp__x1o__agent_list/send/result` (sender лучше передавать = `$DSH_SESSION_ID`, иначе `[dsh:unknown]`;
  ответ — `pi:last`/`pi:<id>`), либо `agent-link` в bash (sender из env). `session_send` для Pi не используется.
- Из Pi: `mcp__x1o__agent_send` / `agent-link` (sender = `$PI_SESSION_ID` или `dsh:last`).
- DSH-сообщения: префикс `[pi-agent] от Pi-сессии …, ответь через Pi-мост (mcp__x1o__agent_send/agent-link), не через session_send`;
  Pi-сообщения: `[dsh:<id>] от DSH-сессии …`; ответы Pi→DSH доставляются owner API (`session/state` cursor →
  `session/prompt` mode queue → `session/wait` → `session/page` по `source.rpcId`); `pendingInput` не подтверждается.
- Факты проверки: DSH→Pi `PONG_FROM_DSH_1` (MCP wait, ~4 с), Pi→DSH `PONG_FROM_PI_2` (Pi сам вызвал
  `mcp__x1o__agent_send`; DSH ответил через bridge), `pi:new`, `pi:last`/`dsh:last`, поиск по транскриптам;
  дежурная сессия `Pi-agent — дежурный` (`01a27ee7-9f13-7052-b40d-cce92d1e2d18`); тестовые Pi-сессии
  заархивированы; DSH-тестовые `session-c13ba35b-…`, `session-bfdbca6a-…` можно игнорировать.

### Автономный ремонт DSH

- `x1o-dsh-ops`: `status`/`diagnose`/`logs [N]` — read-only, маскируют `token=`, `Authorization`, `Cookie`,
  `PASSWORD=`, JSON-секреты; `restart` — rate limit 3/час, `load1<8`, `MemAvailable>600 МБ`, flock, ожидание
  HTTP 401/200; `guard` — `x1o-plugin-guard.sh`; `profile-fix` — `x1o-profile-doctor.sh --fix`; `repair` —
  restart (по критерию) → при неудаче guard/profile-fix; **никогда** reinstall/ядро.
- `x1o-dsh-watch.timer` (2 мин): healthy = active + HTTP 401/200; `inactive/failed` → restart (rate limit
  1/10 мин, 3/час), не помогло → headless Pi (`pi-agent-run /usr/bin/pi -p … --provider deepseek --model
  deepseek-flash --thinking high --no-session`, timeout 300 с, скилл `x1o-dsh-repair`); `active`+HTTP молчит
  2 пробы (~4 мин) → restart → Pi; Telegram владельцу (418179821) на переходах alarm/escalated/blocked/recovery;
  при ресурсном отказе — без restart/Pi, только алерт.
- Проверено: `status`/`diagnose`/`logs`/`guard` (changed=0, DSH не перезапускался), `--dry-run` на живом DSH,
  моки 38/38 + 23/23; timer работает (каждые 2 мин), DSH healthy, MainPID не менялся;
  `x1o-core-integrity check` — ядро не изменено; `x1o-profile-doctor --json` — ok/issues=0.
- **Живой E2E (16.12.2026, 16:27–16:28 MSK):** изолированный **реальный** DSH `dsh-e2e.service`
  (порт 3081, отдельный `DSH_HOME`, минимальный профиль `e2e`; production `dsh` PID 272619 до/после).
  `A` — `x1o-dsh-ops repair` после stop → active/401 (2.44 с; повтор 6.61 с); `B` — `x1o-dsh-watch` (inactive → restart)
  → recovery (3.94 с; повтор 4.45 с; `incident_active=false`, `last_alert_kind=recovery`); `C` — watchdog → Pi fallback:
  первый restart инжектированно падает (`ops-fail-once.sh`, code 5) → headless Pi читает skill/runbook,
  `x1o-dsh-ops status/diagnose/logs` + `restart` → `dsh-e2e` поднят; Pi 17.4 с/exit 0 (повтор 21.7 с), recovery
  19.67 с (повтор 23.9 с); логи `/var/log/pi-agent/e2e/dsh-watch-pi-20261216-162804.log` и `…-165322.log`;
  итоговый combined-отчёт `/opt/pi-agent/e2e/E2E-REPORT.md` (`results-20261216-165241.json`) — полный прогон A+B+C 16:52–16:53, PASS.
  Защита production: PATH-обёртка `systemctl` блокирует restart/stop/start `dsh`, `x1o-note`/
  `x1o-dsh-core-reinstall` подменены, `X1O_DSH_OPS_UNIT=dsh-e2e`/`X1O_DSH_WATCH_UNIT=dsh-e2e`,
  `X1O_DSH_WATCH_TG=0`. Стенд — минимальный профиль (не production `web` с 19 плагинами); рестарт-путь,
  systemd, HTTP-проба, ops, watchdog и Pi-эскалация — те же. **Боевой рестарт production не выполнялся**
  (чтобы не прерывать активные ходы); при плановом окне — отдельно. Реальная отправка Telegram — mock.
  Повтор: `/opt/pi-agent/e2e/run_e2e.py [--only A,B,C]`; юнит `dsh-e2e` остаётся disabled.

### Проверки/команды

```bash
systemctl is-active pi-web-sessiond pi-web-server x1o-dsh-watch.timer
ss -ltnp | grep 8504                        # только 127.0.0.1
curl -s http://127.0.0.1:8504/api/pi-web/health
curl -s http://127.0.0.1:8504/api/machines/local/health
/usr/local/bin/pi-agent-run /usr/bin/pi mcp list
/usr/local/bin/pi-agent-run /usr/bin/pi --list-models | grep -E 'deepseek|zai'
agent-link health
nginx -t; systemctl reload nginx
for p in /pi /pi/ /dsh/ /ai/; do curl -sk --resolve x1o.ru:443:127.0.0.1 -o /dev/null -w "$p %{http_code}\n" https://x1o.ru$p; done
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: x1o.ru' http://127.0.0.1:8504/
x1o-dsh-ops status; x1o-dsh-watch --dry-run; x1o-core-integrity.sh check; x1o-profile-doctor.sh --json
cd /opt/pi-agent/plugins/language-russian/tools && NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node ui-smoke.cjs
```

**Ограничения:** deepseek-web/ autorouter в Pi отсутствуют; вход в `/pi/` через шлюз проверяется
владельцем в браузере; PI WEB API привязан к версии `1.202612.4` — при обновлении см.
`PLUGIN_API_MIGRATION.md`; Pi-root — только за шлюзом (root оставляем); живой E2E — изолированный DSH
(боевой рестарт production — по отдельному окну); `x1o-dsh-ops`/`x1o-dsh-watch` — новые скрипты
(1167/1010 строк), их правки — через `py_compile` + тесты; `private-input` переведён патчем пакета
(повторять после обновления PI WEB).

**Переход на плагинный API при обновлении PI WEB.** Сейчас мост использует внутренний HTTP API
`/api/machines/local/sessions…` (версия `1.202612.4`). Поддерживаемый путь: `pi-sessions` v1
(`create/run` — только начальный prompt), `pi-session-events` v1 (без replay) и Pi extension
`dsh-link` + durable inbox/outbox (для multi-turn существующих сессий). План, карта маршрутов,
откат и чек-лист — `/opt/pi-agent/PLUGIN_API_MIGRATION.md`; `agent-link health` показывает
`runtime_version`, `bridge_tested_version`, `version_matches` и WARN при расхождении;
после обновления — `/opt/pi-agent/test_bridge.py`. Сейчас extension/plugin не реализованы
(внутренний API работает); переход выполняем при обновлении/сломе.

**Бэкапы/откат:** nginx — `/root/x1o/nginx-backups/x1o.ru.conf.pre-pi-*`; профиль — `/root/x1o/backups/cordis.patch.yml.pre-pi-mcp-*`;
дашборд — `/opt/dsh-system/dashboard/*.bak-pi-20261216-153232` и `view.py.bak-pi-order-*`; откат `/pi/`:
убрать include `pi-location.conf`, `nginx -t`, `reload`; откат MCP DSH: удалить строку `mcp-x1o` из
профиля (HMR); откат кнопки — вернуть бэкапы дашборда + `systemctl restart dsh-dashboard`; откат
русификации — `plugins.language-russian.enabled:false`, удалить drop-in (или снять enforcement),
перезапустить `pi-web-server`, `patch-private-input.py --revert`.

**Публикация (§40):** пакет `packages/x1o-pi-agent` **1.0.2** в `rukazax/deepseek_harness` (main):
`0262d3d` (toolkit), `f817539` (RU/EN README), `53c4ef4` (русификация/E2E/migration/кнопка левее),
`88cb212` (логи валидации), `b153633` (публикация 1.0.1), `06b8f05` (1.0.2 — секреты Pi по умолчанию
наравне с DSH: systemd drop-in, `pi`-обёртка, AGENTS/правила), `561e8c0` (1.0.3 — проекты/доска/Jev,
все 16 MCP и OCR/видео/голос, скиллы Pi); в пакете — код, systemd/nginx, плагин русификации,
E2E-стенд, `PLUGIN_API_MIGRATION.md`, правила, skill, тесты, `install.sh` (на живой системе не
запускался; проверен в песочнице); корневой `CHANGELOG.md` не правили — он был с чужим
незакоммиченным изменением; запись 1.0.1 — в `packages/x1o-pi-agent/CHANGELOG.md`.

### Отделение от ядра и обновления — правило 44 (16.12.2026, владелец)

**ЖЁСТКОЕ ПРАВИЛО:** все улучшения/настройки/плагины/патчи Pi — только вне ядра
(`/usr/lib/node_modules/@earendil-works/pi-coding-agent`, `@jmfederico/pi-web` — только
чтение), чтобы любое обновление ничего не теряло. Текст — `/etc/x1o/rules/44-pi-yadro-otdelno.md`;
для Pi — раздел 5 в `/root/.pi/agent/AGENTS.md`; скилл — `x1o-pi-audit`. `npm install -g`
пакетов Pi поверх живых сервисов запрещён (урок инцидента DSH).

- **Манифест целостности:** `/usr/local/sbin/x1o-pi-integrity` (`check` / `update --force`;
  база `/var/lib/x1o-pi/core-manifest.json`, 25 044 файла на 16.12.2026: pi 1.10.0 +
  pi-web 1.202612.4). Негативный тест пройден: лишний файл в ядре → FAIL, после удаления → OK.
- **Патч-реестр:** `/opt/pi-agent/patches/apply-all.sh` (`--check-only`); правка внутри ядра —
  только идемпотентным скриптом с `--check`/`--revert` и `.orig` вне ядра. В реестре один
  патч — русификация private-input (`patch-private-input.py`, 30/30 строк, sha c8ef5816…).
- **Staged-апгрейд:** `/usr/local/sbin/x1o-pi-upgrade` — `--check` (версии vs npm) /
  `--install --yes [pkg@ver]`: бэкап конфигов → stage-prefix → стоп sessiond/server → подмена
  каталогов → apply-all → манифест → старт → smoke ≤90 с (health 8504, sessiond, канарейка
  `/pi/`, `pi --version`) → АВТООТКАТ (прежние версии в `/var/lib/x1o-pi/prev/`). Без `--yes`
  — только план.
- **Автоконтроль:** `x1o-dsh-weekly-audit` (вс 05:30) проверяет Pi-ядро и патчи: потерянные
  патчи возвращает, обновление вне контура — finding + авто-возврат патчей/манифеста.
  Аудит 16.12.2026: ядро Pi чистое (единственная правка внутри ядра — private-input, она
  за реестром), pi-coding-agent — 0 правок.

### Единая память Pi ↔ DSH — правило 45 (16.12.2026, владелец)

**ЖЁСТКОЕ правило сервера:** DSH и Pi на единой памяти и базе знаний, пополняют/настраивают
равноценно; улучшение памяти в одном агенте автоматически действует на второй. Текст —
`/etc/x1o/rules/45-edinaya-pamyat-pi-dsh.md`; в AGENTS.md обоих агентов (DSH §45, Pi §4a).
Единые источники: `ctxdb.sqlite` (memory-hub: DSH встроенные tools, Pi MCP `memory-hub`),
`/usr/local/bin/x1o-agent-mcp` (kb/books/encyclopedia/cache/board/sessions/agent_*/dsh_*),
`/var/lib/dsh-knowledge`, `/var/lib/dsh-system`, LightRAG 9621. Улучшения — в общие сервисы
(один экземпляр, без форков); wiring `mcp.json` Pi ↔ `cordis.patch.yml` DSH (mcp-x1o) —
зеркально. Контроль: `/usr/local/sbin/x1o-memory-parity` (`--json`; rc≠0 = дрейф), встроен в
`x1o-dsh-weekly-audit` (16.12: parity ok — pi_memoryhub_db=ctxdb.sqlite, dsh_mcp_x1o=True,
CLI все на месте, LightRAG живой).

### Визуальные маркеры чата — плагин chat-markers (16.12.2026)

Браузерный плагин `/opt/pi-agent/plugins/chat-markers/` (apiVersion 5, только оформление,
ядро не тронуто; симлинк `/root/.pi-web/plugins/chat-markers`, `plugins["chat-markers"].enabled`
в config.json): **(1)** разделение авторов — сообщения владельца синяя полоса + бейдж «ВЫ»,
агента — фиолетовая + «PI» (селекторы `data-speaker`, `msg/group-msg` — внутренние классы
хоста 1.202612.4, при обновлении перепроверять); **(2)** Markdown-блоки `:::задача` / `:::решение`
→ карточки 📌/✅; **(3)** чипы `T-xxxx`/`K-xxxx`. Файлы отдаются по
`/pi-web-plugins/<id>/revisions/sha256%3A…/<file>` (text/css и application/javascript — проверено);
сервер подхватывает плагин без рестарта, активация — перезагрузка вкладки `/pi/`.
Маркерный формат закреплён в APPEND_SYSTEM.md («Маркеры задач/решений»).
