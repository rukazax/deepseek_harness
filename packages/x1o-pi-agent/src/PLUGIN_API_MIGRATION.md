# Переход с внутреннего PI WEB API на плагинный — план на обновление (16.12.2026)

**Статус:** мост `/opt/pi-agent/x1o_bridge.py` сейчас работает на **внутреннем** HTTP API PI WEB
`1.202612.4` (`/api/machines/local/projects…sessions…messages…`). Версия зафиксирована в
`TESTED_PI_WEB_VERSION`; `agent-link health` предупреждает при расхождении, `test_bridge.py`
проверяет контракт. Переход на поддерживаемый плагинный путь выполняется **при обновлении
PI WEB** (или раньше, если внутренний API изменится). Решение владельца 16.12.2026: root остаётся.

## 1. Что именно используется (внутренние маршруты)

| Назначение | Маршрут PI WEB (внутренний, не публичный контракт) |
|---|---|
| Проекты/workspace | `GET /api/machines/local/projects`, `GET …/projects/<id>/workspaces` |
| Список сессий | `GET …/sessions?cwd=<path>` (массив; без `cwd` → 400; архивные `archived:true`) |
| Создание/имя/архив | `POST …/sessions {cwd}`, `POST …/sessions/<id>/name {cwd,name}`, `POST …/sessions/<id>/archive {cwd}` |
| Сообщение | `POST …/sessions/<id>/prompt {cwd,text,streamingBehavior}` (`followUp`/`steer`) |
| Ожидание/чтение | `GET …/sessions/<id>/status?cwd=`, `GET …/sessions/<id>/messages?cwd=`, poll до idle |
| Health/версия | `GET /api/pi-web/health`, `GET /api/machines/local/health` (`runtimeVersion`) |

DSH-сторона (`session/list|create|prompt|state|wait|page` через owner API `127.0.0.1:3080`) —
отдельный контракт; DSH-обновление проверяется тем же `test_bridge.py`, но на PI WEB API не влияет.

## 2. Как устроен поддерживаемый путь (по докам PI WEB 1.202612.4)

- **Server plugin capability `pi-sessions` v1** (`PI_WEB_HOST_PI_SESSIONS_CAPABILITY`):
  - `create({projectId, workspaceId})` — опубликовать сессию без prompt;
  - `run({projectId, workspaceId, prompt, model?, thinkingLevel?})` → `{sessionId, completion}`;
    `completion` ждёт **только начальный** prompt (`completed|failed|cancelled`), не последующие ходы;
  - после публикации сессия принадлежит пользователю; `run` не является каналом multi-turn.
- **`pi-session-events` v1** (`PI_WEB_HOST_PI_SESSION_EVENTS_CAPABILITY`): `connect(selection)` →
  `on/emit/close` поверх `pi.events`; **без replay**, fire-and-forget; только для сессии, уже
  размещённой на машине.
- **Pi extension в PI WEB** (пакет в `settings.json → packages`): `pi.registerTool`,
  `pi.registerCommand`, hooks (`before_agent_start`, `agent_settled`), `pi.sendUserMessage`,
  `pi.events`, `pi.exec`, `fetch`. Встроенного durable inbox нет — очередь наша.
- **Custom editors/widgets и `ctx.newSession()/switchSession()`** в extension не поддерживаются.
- **`pi-web.host/session-state`** — приватное JSON-состояние сессии (≤64 KiB), durable.
- Документация: `/usr/lib/node_modules/@jmfederico/pi-web/docs/plugins.md` (разделы
  «Conversations and companion extensions», «Private session state», «Local development»),
  `docs/config.md`; публичные контракты — `@jmfederico/pi-web/plugin-api`,
  `@jmfederico/pi-web/server-plugin-api`.

**Вывод:** поддерживаемый путь для существующих multi-turn сессий — **Pi extension `dsh-link` +
durable inbox/outbox**; для новых задач — server plugin с `pi-sessions.run()`. Один владелец
сессий: PI WEB sessiond (у Pi extension) либо RPC-мост; одну сессию не отдавать двум владельцам.

## 3. План перехода (выполнять при обновлении PI WEB)

### 3.1 До обновления
1. Зафиксировать текущее: `agent-link health --json` (`runtime_version`), `pi-web --version`,
   `systemctl status pi-web-sessiond pi-web-server`.
2. Бэкап: `cp -a /root/.pi-web /root/x1o/backups/pi-web-$(date +%Y%m%d-%H%M%S)` и
   `/root/.config/pi-web/config.json`, `/root/.pi/agent/{settings,mcp}.json`,
   `/opt/pi-agent`; проверить, что дежурная Pi-сессия не нужна в этот момент.
3. Убедиться, что активных важных ходов нет (рестарт `pi-web-sessiond` их прервёт; `pi-web-server`
   можно рестартовать отдельно — он gateway и сессии не убивает).

### 3.2 Обновление и проверка
1. Обновить `@jmfederico/pi-web` до новой версии (по инструкции PI WEB; версия пинится в
   `/etc/x1o/runbook.md` 12pi). При обновлении `sessiond` — перезапустить оба юнита.
2. `agent-link health`: если `runtime_version != 1.202612.4` — появится WARN; это ожидаемо.
3. `/opt/pi-agent/test_bridge.py --reuse-dsh` (создаёт/переиспользует тестовую DSH-сессию;
   НЕ запускать в активный рабочий час без нужды) — проверить list/send/result/поиск/health.
   Если тесты прошли — можно оставить текущий мост, зафиксировав новую версию в
   `TESTED_PI_WEB_VERSION` и README/runbook; переход на плагинный API не обязателен, но
   версия в guard обновляется.
4. Если внутренний API изменился/сломан — перейти к 3.3 (или откатить PI WEB на 1.202612.4).

### 3.3 Переход на плагинный путь (если нужен/при сломе внутреннего API)
1. **Pi extension `dsh-link`** (`/root/.pi/agent/extensions/dsh-link/` или пакет в
   `settings.json → packages`):
   - `pi.registerTool` `dsh_send/dsh_list/dsh_result` (или оставить MCP `x1o` как есть — он
     работает независимо от PI WEB API и уже проверен);
   - `fs.watch`/poll на `/var/lib/x1o-bridge/inbox/<piSessionId>/<msgId>.json` с идемпотентностью
     по `msgId`, догрузка непрочитанного при старте; вызов `pi.sendUserMessage(text)` в нужной
     сессии; на `agent_settled` (не `agent_end`) писать финальный assistant text в
     `/var/lib/x1o-bridge/outbox/<msgId>.json`; `before_agent_start` — при необходимости
     контекст отправителя;
   - durable-состояние только в файлах (события `pi.events` без replay);
   - не полагаться на `ctx.newSession()/switchSession()`.
2. **Server plugin (новые задачи):** capability `pi-sessions` v1 `run()` для `pi:new`/автономных
   задач; `pi-session-events` v1 — для событий; `pi-web.host/session-state` — если нужно
   состояние; запуск из bridge — через PI WEB plugin API/peer, не через приватный prompt.
3. **Bridge:** переключить DSH→Pi доставку на inbox (файл + уведомление extension); Pi→DSH
   оставить owner API DSH (`session/state→prompt→wait→page`); `pi:last`/`dsh:last` сохранить.
   Для строгого per-turn автономных задач при желании — отдельный RPC-пул (`pi --mode rpc`),
   не смешивая сессии с PI WEB.
4. Проверки: E2E `PONG_FROM_DSH_1`/`PONG_FROM_PI_2` (см. `/opt/pi-agent/README.md`), `pi:new`,
   multi-turn в существующую сессию через inbox, рестарт `pi-web-sessiond` — непрочитанный inbox
   не теряется, нет owner-cookie/`token=` в логах extension, `/pi/` UI и `/ai/` работают.

### 3.4 Откат
- `npm i -g @jmfederico/pi-web@1.202612.4` (или из бэкапа npm-кэша), `systemctl restart
  pi-web-sessiond pi-web-server`; восстановить `/root/.pi-web` и конфиги из бэкапа; проверить
  `agent-link health` + `test_bridge.py`; `x1o-note`.
- Плагин/extension можно отключить в `settings.json`/`plugins.<id>.enabled:false`, не удаляя код.

## 4. Что уже делает мост для защиты от обновления

- `agent-link health` / `x1o_bridge.health()`: отдаёт `runtime_version`, `bridge_tested_version`,
  `version_matches`; при расхождении — WARN с указанием на этот файл и `test_bridge.py`.
- `TESTED_PI_WEB_VERSION = "1.202612.4"` в `/opt/pi-agent/x1o_bridge.py`.
- `test_bridge.py` — live-проверка контракта (22 PASS на 16.12.2026); запускать после обновления.
- `/etc/x1o/runbook.md` 12pi и `/etc/x1o/rules/43-pi-agent.md` — чек-лист обновления PI WEB.

## 5. Что не сделано сейчас (осознанно)

- Pi extension `dsh-link` и server plugin `pi-sessions` **не реализованы**: текущий внутренний
  API работает на 1.202612.4, а extension/inbox — отдельная задача, которую делаем при
  обновлении/сломе (или по отдельному указанию). Один владелец сессий — PI WEB sessiond.
- Версия PI WEB не обновлялась; `deepseek-web`/`autorouter` в Pi по-прежнему не подключены.
