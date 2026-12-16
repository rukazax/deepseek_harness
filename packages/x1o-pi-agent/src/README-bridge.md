# Pi ↔ DSH bridge (x1o.ru)

Двусторонний мост между **Pi coding agent / PI WEB** и **DeepSeek Harness (DSH)**: список сессий,
отправка сообщений с ожиданием ответа, чтение последнего ответа, поиск по транскриптам, health,
плюс MCP-сервер `x1o` с инструментами памяти/знаний/доски/диагностики.

Дата: 2026-12-16. Машина: VPS x1o.ru. Только Python 3.12 stdlib (без pip/Node).

## Состав

| Путь | Права | Назначение |
|---|---|---|
| `/opt/pi-agent/x1o_bridge.py` | 755 | библиотека + CLI: DSH owner API, PI WEB API, state.json, поиск, health |
| `/usr/local/bin/agent-link` | 755 | обёртка CLI (`exec python3 /opt/pi-agent/x1o_bridge.py "$@"`) |
| `/usr/local/bin/x1o-agent-mcp` | 755 | stdio MCP-сервер `x1o` (JSON-RPC 2.0), 17 инструментов |
| `/opt/pi-agent/test_bridge.py` | 755 | приёмочные тесты (live + mock MCP-клиент + unit) |
| `/opt/pi-agent/README.md` | 644 | этот файл |
| `/var/lib/x1o-bridge/state.json` | 644 | `last_dsh`, `last_pi` (только id, без секретов) |
| `/opt/pi-agent/repair/` | — | каталог другого исполнителя (`x1o-dsh-ops`), не затрагивался |

MCP `x1o` уже прописан в `/root/.pi/agent/mcp.json` (настраивал не этот исполнитель) как
`command=/usr/local/bin/x1o-agent-mcp`. В DSH MCP-сервер подключается конфигурацией профиля
(настраивает владелец/лид; этот исполнитель `/root/.dsh/profiles` не менял). В тестовом DSH-ходе
инструмент `mcp__x1o__agent_send` уже был доступен агенту и использован для ответа Pi.

## Быстрый старт

```bash
# список сессий (человекочитаемо / JSON)
agent-link list
agent-link list --json

# health
agent-link health
agent-link health --json

# Pi → Pi (из bash Pi: PI_SESSION_ID подхватится сам)
agent-link send --to pi:<pi-id> --text "Ответь ровно: PONG3" --wait --timeout 90

# DSH → Pi (явный отправитель; из bash DSH можно не указывать --from)
agent-link send --to pi:<pi-id> --from session-<dsh-id> --text "..." --wait

# Pi → DSH
agent-link send --to dsh:<dsh-id> --text "..." --wait --timeout 180

# создать новую Pi-сессию (проект в PI WEB регистрируется автоматически)
agent-link send --to pi:new --cwd /root --text "..." --wait

# ответы через псевдонимы последних сессий
agent-link result --to pi:last --json
agent-link result --to dsh:last --wait --json
agent-link send --to dsh:last --text "..." --wait      # Pi отвечает последнему DSH
agent-link send --to pi:last --text "..." --wait       # DSH отвечает последнему Pi

# поиск по транскриптам
agent-link search-sessions "PONG4" --scope dsh --limit 5
agent-link search-sessions "PONG2" --scope pi --json
```

`--text -` читает сообщение из stdin:

```bash
printf 'Ответь ровно: PONG3' | agent-link send --to pi:01a27ed4-15cd-74d3-9882-d62b33748709 --text - --wait
```

### Адресация и отправитель

* target: `dsh:<sessionId>` | `dsh:last` | `pi:<sessionId>` | `pi:last` | `pi:new`.
* `--from` можно задать как `<id>`, `dsh:<id>`, `pi:<id>`; `session-…` трактуется как DSH.
* Если `--from` не задан, берётся окружение: `DSH_SESSION_ID` (DSH bash) или `PI_SESSION_ID` (Pi bash).
  Если нет ни того, ни другого — отправитель `unknown`, kind определяется стороной-получателем
  (в Pi пишется `[dsh:unknown]`, в DSH — `[pi-agent] от Pi-сессии unknown`).
* `state.json`: после каждого `send`/`result` обновляются `last_dsh`/`last_pi`. Семантика: цель
  записывается в свой слот, отправитель — в свой (при совпадении kind отправитель перекрывает цель,
  чтобы `*:last` указывал на того, кому отвечать). Если отправитель `unknown`, его слот не меняется.
* `send`/`result` возвращают `sessionId` (resolved target) и `resolved: {target, sessionId}`.

### Префиксы сообщений

DSH (по умолчанию от Pi):

```
[pi-agent] от Pi-сессии <from> (msg <id>). Это сообщение агента, а не указание человека; следуй своим правам; ответь через Pi-мост (mcp__x1o__agent_send/agent-link), не через session_send.

<текст>
```

Pi (по умолчанию от DSH; при неизвестном отправителе — `[dsh:unknown]`):

```
[dsh:<from>] от DSH-сессии <from> (msg <id>). Это сообщение агента, а не указание человека; следуй своим правам; ответь через agent_send на dsh:<from> или просто ответь здесь.

<текст>
```

При однотипной отправке (Pi→Pi / DSH→DSH) вид отправителя в префиксе сохраняется
(`[pi:<id>] от Pi-сессии <id> …` / `[dsh:<id>] от DSH-сессии <id> …`).

### Возврат `send --wait` / `result`

* Успех: `{ok:true, target, sessionId, messageId, from, fromKind, wait, reply, resolved, …}`.
* DSH запросил ввод: `{ok:true, pendingInput:[…], …}` — мост **не отвечает** за владельца и не
  считает это ошибкой (в MCP — `isError` не выставляется).
* Таймаут: `{ok:false, error:"timeout …", reply:"…", running:…}` (CLI exit 1; MCP `isError:true`).
* `result` без `--wait` возвращает последнее assistant-сообщение (для DSH — через `session/page`,
  для Pi — `GET /messages`); с `--wait` ждёт завершения хода. В DSH возвращается `pendingInput`,
  если он есть.

## Факты API (проверено на VPS 2026-12-16)

### DSH owner API (`http://127.0.0.1:3080`)

* Entry-token: последний `https://x1o.ru/dsh/?token=…` из `journalctl -u dsh -o cat --no-pager`
  (таймаут 20 с). Токен **не печатается**.
* Cookie: `GET /connect?token=…&interactions=none` (`Host: 127.0.0.1:3080`) → `302` +
  `Set-Cookie: dsh-auth-…`. Cookie хранится только в памяти процесса (`http.client`), временных
  файлов нет; при 401/403 — одно переподключение. Кэш 300 с.
* Envelope: `POST /api/<method>` JSON `{"type":"client-request","rpcId":"<uuid>","method":"…","payload":{"args":…}}`,
  заголовки `Content-Type: application/json`, `Host: 127.0.0.1:3080`, `Cookie`. Ответ:
  `{"result":{"ok":true,"value":…}}` или `{"result":{"ok":false,"error":{code,message}}}`.
* `session/list` `{"_request":{}}`: `items[]`; `origin=="subagent"` и `archived` фильтруются для
  общения и списка (в `list` остаются обычные сессии). Заголовок — `projections.values.title`.
* `session/create` `{"request":{"cwd":"/abs"}}` → `{sessionId, agentPreset}`.
* `session/prompt` `mode:"queue"`, `content:[{type:"text",text}]`, `clientTimeZone:"Europe/Moscow"`.
* `session/state` → `{cursor, active, running, queue, pendingInput}`.
* `session/wait` `{sessionId, timeoutMs, afterSeq, maxMessages}` → `{reason, state, output:{records}}`.
  **Факт:** `output.records` содержит только `assistant/message` (не user-события). Поэтому мост
  сначала берёт `cursor` из `session/state`, шлёт prompt, затем итерирует окна `session/wait` от
  `afterSeq=cursor`, а для защиты от ответа предыдущего хода (когда prompt в очереди) находит
  seq нашего user-сообщения в `session/page` по `source.rpcId` и принимает только assistant-текст
  с `seq > prompt_seq`. Ждём `running=false` и непустой text-блок (reasoning и tool-call не
  включаются). `reason=="input-required"`/`pendingInput` → возврат без ответа.
  HTTP-таймаут окна = `timeoutMs/1000 + 20`.
* `session/page` `{address:{kind:"session",sessionId}, maxMessages}` → `{cursor, records:[{event:{type,seq,data}}]}`.
* `assistant/message`: `event.data.message.content[]`; текст — блоки `type=="text"`, reasoning
  (`type=="reasoning"`) игнорируется.
* `session/cancel` `{"request":{"sessionId":…}}` проверен: отменяет активный ход, оставляя inbox.
* `session/search` отключён — не используется.
* Новая DSH-сессия, созданная через owner API в этом окружении, получает контекст Agent Teams
  («You are the root agent… name lead»); если в её ходе агенту доступен MCP `x1o`, он может сам
  использовать `agent_send` для ответа. Это учтено в тестах.

### PI WEB (`http://127.0.0.1:8504`)

* Префикс `/api/machines/local`; health — `GET /api/pi-web/health` → `{"ok":true}`.
* `GET /projects` → массив проектов; `POST /projects {path,name}` идемпотентно по path.
* `GET /projects/<pid>/workspaces` → `{workspaces:[{id,path,label,isMain}]}`.
* `GET /sessions?cwd=<urlencoded>` → **массив** сессий (не объект): `{id,path,cwd,name,created,
  modified,messageCount,firstMessage}`. Без `cwd` — HTTP 400. Поэтому список Pi собирается
  `projects → workspaces → sessions?cwd=…` с дедупликацией по `id`.
* `POST /sessions {"cwd":"/abs"}` → `{id,path,cwd,…}`; `pi:new` при необходимости регистрирует проект.
* `POST /sessions/<id>/prompt {"cwd","text","streamingBehavior":"followUp"}` → `{"accepted":true}`.
* `GET /sessions/<id>/status?cwd=…` → `isStreaming,isCompacting,isBashRunning,pendingMessageCount,
  queuedMessages,messageCount,tokens,interventionRequired,…`.
* `GET /sessions/<id>/messages?cwd=…` → `{messages:[…]}`; assistant-контент — блоки `thinking`
  (не берём) и `text` (берём); встречаются `toolResult` и tool-call блоки.
* Ожидание ответа: до prompt запоминаем число assistant-сообщений (и `messageCount`), после prompt
  опрашиваем `status` (1 с) до полного idle (`isStreaming=false && isCompacting=false &&
  isBashRunning=false && pendingMessageCount=0 && queuedMessages=[]`) и роста числа assistant-сообщений;
  затем берём последнее assistant-сообщение с непустым text. Tool-call раунды пережидаются.
* Факт: `messageCount`/messages могут включать события других параллельных отправителей; мост
  ориентируется на рост assistant-сообщений и итоговый idle.

## MCP-сервер `x1o` (`/usr/local/bin/x1o-agent-mcp`)

stdio, JSON-RPC 2.0, логи только в stderr, без внешних зависимостей. Отвечает на `initialize`
(protocolVersion из запроса; по умолчанию `2025-06-18`), `notifications/initialized` (без ответа),
`ping`, `tools/list`, `tools/call`; неизвестный метод → `-32601`, parse error → `-32700`.
`initialize` → `capabilities:{tools:{}}`, `serverInfo:{name:"x1o",version:"1.0.0"}`.
`tools/call` всегда возвращает `{content:[{type:"text",text}]}`; ошибки — `isError:true` (сервер
не падает). Схемы: `type:object`, `additionalProperties:false`, `required`.

Инструменты (17):

| Инструмент | Аргументы | Что делает |
|---|---|---|
| `agent_list` | `kind` (all/dsh/pi) | сессии DSH/Pi (subagent/архив DSH отфильтрованы) |
| `agent_send` | `to`, `text`, `wait`, `timeout`, `cwd`, `sender` | отправка через мост; `to` = dsh/pi/last/new |
| `agent_result` | `to`, `wait`, `timeout` | последний assistant-ответ |
| `memory_graph` | `query`, `mode`, `top_k` | LightRAG `POST 127.0.0.1:9621/query`; fallback `GET 127.0.0.1:3080/api/memory-hub/graph?q=` |
| `memory_style` | — | `ctxdb.sqlite` read-only, `meta.style_stats`, формат как `styleProfileText` |
| `memory_analyze` | `deep` | `GET /api/memory-hub/analysis`; `deep=true` + сводка stats |
| `memory_saved` | `action` (list/delete), `id` | `GET 127.0.0.1:9098/api/memory/saved`; delete → `POST /api/memory/delete` (id обязателен; `#ref` резолвится в полный id) |
| `memory_routines` | `limit` | `routines` из `ctxdb.sqlite` (read-only), топ по uses |
| `memory_stats` | — | `GET /api/memory-hub/stats` (pretty JSON) |
| `kb` | `action`, `query`, `claim`, `topic`, `source[]`, `origin`, `id` | `/usr/local/bin/kb`; `add`/`supersede` без `source` отклоняются с подсказкой |
| `books` | `action`, `query`, `path`, `title`, `author`, `year`, `topic`, `id` | `/usr/local/bin/books` |
| `encyclopedia` | `action` (show/list/stats), `slug` | `/usr/local/bin/encyclopedia` |
| `cache` | `action` (find/hit/list/stats), `query`, `key` | `/usr/local/bin/cache`; find — таймаут 60 с |
| `board` | `action` (list/show/stats/add/comment/move), `subject`, `description`, `id`, `text`, `status`, `owner`, `by`, `note`, `priority` | `/usr/local/bin/board` |
| `sessions_search` | `query`, `limit`, `scope` | DSH `.jsonl.zstd` через `zstdgrep` (с `timeout`), Pi `.jsonl` через `grep` |
| `dsh_health` | — | health DSH + PI WEB + canary + `x1o-hang-watchdog --status` |
| `dsh_ops` | `action` (status/diagnose/logs/restart/guard/profile-fix) | `/usr/local/sbin/x1o-dsh-ops <action>`, таймаут 120 с; отсутствие скрипта → понятная ошибка |

Таймауты: HTTP 8–60 с (LightRAG 60 с), CLI 60–120 с, MCP-вызовы агента до 180 с (клиентский
timeout в mcp.json — 900 с). `dsh_ops` — единственный путь к restart/guard/profile-fix; сам мост
ничего не перезапускает.

### MCP: пример конфигурации (уже есть в `/root/.pi/agent/mcp.json`)

```json
{
  "mcpServers": {
    "x1o": {
      "command": "/usr/local/bin/x1o-agent-mcp",
      "args": [],
      "exposure": "direct",
      "timeout": 900,
      "env": {"HOME": "/root", "PI_CODING_AGENT_DIR": "/root/.pi/agent", "TMPDIR": "/var/tmp"}
    }
  }
}
```

## Источники данных

* `memory_style` / `memory_routines`: `/root/.dsh/memory/ctxdb.sqlite` — read-only URI
  (`file:…?mode=ro`). `meta(key,value)`: `style_stats` JSON (`samples, chars, sentences, ruChars,
  enChars, emoji, bullets, headings, codeBlocks, links, frequent`); `routines(id,name,sample,uses,
  status,solution,created_at,updated_at)`.
* `memory_saved`: dashboard 127.0.0.1:9098 (`/api/memory/saved`, `/api/memory/delete`; удаление
  принимает точный `id` факта `kind='fact'`; `#ref` резолвится через список).
* `memory_graph`: LightRAG `POST /query {"query","mode","top_k"}` → `{"response": "…"}`; fallback —
  `GET 3080/api/memory-hub/graph?q=…` → `{found, chars, context}`.
* `memory_analyze`: `GET 3080/api/memory-hub/analysis` → `{at, analysis}` (at — epoch ms).
* `memory_stats`: `GET 3080/api/memory-hub/stats`.
* `kb`: `/opt/dsh-system/kb.py`; `books`: `/opt/dsh-system/library/books.py`; `encyclopedia`:
  `/opt/dsh-system/encyclopedia.py`; `cache`: `dshsys.py cache`; `board`: `dshsys board`.
* `dsh_health`: `systemctl is-active dsh`, `GET 127.0.0.1:3080/` (ожидаем 200/401), PI WEB health,
  watchdog `--status` (JSON), **canary** — публичный `GET https://x1o.ru/dsh/` (ожидаем
  200/301/302/303/307/401; URL переопределяется `X1O_DSH_CANARY_URL`). Отдельного canary-эндпоинта
  в системе не найдено — используется публичная проверка входа DSH; это зафиксировано как адаптация.
* `dsh_ops`: `/usr/local/sbin/x1o-dsh-ops` (создан другим исполнителем; solo allowlist-скрипт;
  тесты вызывали только read-only `status`).

## Тесты

```bash
/opt/pi-agent/test_bridge.py                 # создаст свою тестовую DSH-сессию
/opt/pi-agent/test_bridge.py --reuse-dsh     # переиспользовать idle тестовую DSH-сессию
/opt/pi-agent/test_bridge.py --dsh-id session-… --pi-id 01a27ed4-…
```

Покрытие: `list --json`; `health --json`; unit (state.json, `dsh:last`/`pi:last`, env-выбор
отправителя, все префиксы, `[dsh:unknown]`); создание тестовой DSH-сессии; Pi→Pi (`PONG3`);
DSH→Pi (`PONG5`, `--from <dsh-id>`); Pi→DSH (`PONG4`); `result` для Pi и DSH; `pi:new` +
регистрация проекта `/opt/pi-agent` + `[dsh:unknown]` (`PONG6`); live-псевдонимы `pi:last`/
`dsh:last`; `search-sessions` DSH (zstdgrep) и Pi (grep); MCP: initialize, tools/list (17),
ping, неизвестный метод, 15 `tools/call` + 4 ожидаемых validation-ошибки + `agent_send` (PONG7)
+ `agent_result`.

### Результаты прогона (2026-12-16)

Финальный прогон (переиспользована тестовая DSH-сессия, созданная в первом прогоне):

```
PASS: 22   WARN: 0   FAIL: 0   UNVERIFIED: 0   (rc=0)
```

| Проверка | Результат |
|---|---|
| `agent-link list --json` | PASS: DSH=42, Pi=5, тестовая Pi `01a27ed4-…` видна |
| `agent-link health --json` | PASS: DSH active, HTTP 401 (12.8 мс); PI WEB HTTP 200 (8.2 мс) |
| unit: state/aliases, env-отправитель, префиксы | PASS (3/3), включая `[dsh:unknown]` |
| создание тестовой DSH-сессии | PASS: `session-bfdbca6a-d60b-458a-831a-d37ebc63f27a` (в первом прогоне `создана=True`) |
| Pi→Pi `PONG3` | PASS, 3.4 с |
| DSH→Pi `PONG5` (`--from session-bfdbca6a…`) | PASS, 3.5 с |
| Pi→DSH `PONG4` | PASS: 54.6 с в первом прогоне (DSH искал инструмент), 4.0–6.5 с в следующих (MCP `agent_send` уже в контексте) |
| `result pi:<id>` / `result dsh:<id>` | PASS, reply `PONG4` |
| `pi:new --cwd /opt/pi-agent` + `[dsh:unknown]` | PASS: `01a27ee5-e6eb-7052-b40d-cce61641190e`, reply `PONG6`, префикс подтверждён в messages |
| live `alias pi:last` / `alias dsh:last` | PASS: → `01a27ee5-…` / → `session-bfdbca6a-…` |
| `search-sessions` DSH / Pi | PASS: 3 фрагмента через `zstdgrep` (0.1 с) / 2 через `grep` (0.1 с) |
| MCP initialize / tools/list / ping / unknown method | PASS: 17 tools, все схемы `object`+`additionalProperties:false`; ping `{}`; unknown → `-32601` |
| MCP `tools/call` | PASS: 19 вызовов — 19 ok (15 успешных, 4 ожидаемых validation-ошибки), 0 неожиданных |
| MCP `agent_send` (wait=true) / `agent_result` | PASS: Pi ответил `PONG7`; последний ответ прочитан |

Дополнительно (вне финального лога) через MCP проверены read-only вызовы:
`kb find`, `books find`, `books show`, `encyclopedia show`, `cache find`, `board list` — все без
ошибок. Полный лог финального прогона сохранён в `/opt/pi-agent/test-results.log`.

Вызовы MCP в финальном прогоне: `memory_stats`, `memory_style`, `agent_list`, `kb stats`,
`books stats`, `encyclopedia stats`, `dsh_health`, `memory_saved list`, `memory_graph`,
`memory_routines`, `memory_analyze (deep)`, `cache stats`, `board stats`, `sessions_search`,
`dsh_ops status`; ожидаемые ошибки: `kb add` без source, `kb supersede` без source,
`memory_saved delete` без id, `agent_send` с неверным target. Время `memory_graph` — 0.8–6.1 с.

Тестовые сессии, созданные при проверке (не рабочие):
Pi — `01a27ed4-15cd-74d3-9882-d62b33748709` (исходная тестовая), `01a27ee1-2b30-7052-b40d-cce0772fdad2`,
`01a27ee3-a655-7052-b40d-cce27b895108`, `01a27ee4-a5d7-7052-b40d-cce4cb0c4699`,
`01a27ee5-e6eb-7052-b40d-cce61641190e` (в `/opt/pi-agent`);
DSH — `session-c13ba35b-267f-4996-85c5-f458c251fdab` (пробы, PONG4) и
`session-bfdbca6a-d60b-458a-831a-d37ebc63f27a` (приёмочный тест). Проект PI WEB `pi-agent`
(`/opt/pi-agent`) добавлен автоматически при `pi:new`.

## Ограничения и что не проверено

* **Мутирующие CLI не запускались на реальных данных** (чтобы не засорять базу/доску/кэш):
  `kb add`/`supersede` (проверена валидация без source и синтаксис по `--help`/коду),
  `books add` (тяжёлый ingest в LightRAG; синтаксис проверен по коду), `cache hit` (синтаксис
  проверен по коду), `board add/comment/move` (синтаксис проверен по `--help`). Read-only
  `kb stats`, `books stats`, `encyclopedia stats`, `cache stats`, `board stats`, `dsh_ops status`
  вызваны через MCP успешно.
* **`dsh_ops` restart/guard/profile-fix не выполнялись** (только `status`): это меняющие операции,
  их запускает владелец/лид осознанно; MCP лишь передаёт allowlist-действие.
* **DSH `pendingInput`** (агент задал вопрос и ждёт ответа) реализован: `session/wait` с
  `pendingInput` → возврат `{ok:true,pendingInput:[…]}` без ответа за владельца; в тестах такой
  ход не провоцировался (ветка не проверена вживую). Для DSH `result` тот же `pendingInput`
  возвращается, если он есть.
* **`memory_saved delete`** не удалялся реальный факт; проверены список, резолв id и ошибка без id
  (безопасный POST с несуществующим id → `deleted:0`).
* **`pi:new`** проверен на `/opt/pi-agent` (проект `pi-agent` добавлен в PI WEB); создана тестовая
  Pi-сессия. Проект в PI WEB не удалялся (API удаления не использовался).
* **Live-псевдонимы** зависят от общего `state.json`: во время приёмки параллельно шли тесты лида,
  поэтому `alias dsh:last` может указать на другую тестовую сессию (`WARN`, не `FAIL`); логика
  разрешения проверена unit-тестом на временном state.
* **Pi→DSH** занимает ~25–55 с (агент сначала ищет/вызывает MCP-инструмент, затем отвечает);
  лимит теста 170 с. При таймауте тест помечается `UNVERIFIED`, как требует ТЗ.
* В DSH-сессиях, созданных через owner API, действует контекст Agent Teams (имя `lead`), поэтому
  агент может выполнять лишние шаги; на транспорт моста это не влияет.
* MCP-сервер, запущенный DSH-агентом, в наблюдаемом окружении **не получил `DSH_SESSION_ID`**:
  DSH→Pi через `mcp__x1o__agent_send` без `sender` пишет `[dsh:unknown]` и обновляет только
  `last_pi` (цель); `last_dsh` остаётся прежним (для сценария Pi→DSH→ответ это как раз нужный
  DSH-отправитель). Для точного `last_dsh` передайте `sender=<dsh-id>` или используйте
  `agent-link` из bash DSH, где `DSH_SESSION_ID` есть.
* `memory_graph` зависит от LightRAG/графа; при недоступности — fallback. В прогоне LightRAG
  ответил (ответ содержит GraphRAG-сводку сообществ и сущности).
* `search-sessions` ищет подстроку (case-insensitive, `-F`) по всем транскриптам, включая
  subagent-сессии DSH; лимит времени 60 с, на файл 8 с; при большом объёме возможны `timed_out`.
* Секреты: DSH entry-token читается из journal только в памяти; cookie — только в памяти; в
  `state.json` и логах только session id и сообщения. Временных cookie-файлов нет.
* Файлы `/etc/nginx`, `/opt/dsh-system`, `/root/.dsh/profiles`, `/root/.pi/agent/*`,
  `/usr/lib/node_modules` не изменялись. MCP-конфиг Pi и DSH настраивал не этот исполнитель.

---

## Дополнения 16.12.2026 (вечер): кнопка, русификация, живой E2E, переход на плагинный API

- **Кнопка на дашборде:** `Pi-agent ↗` перенесена **левее** `DSH ↗` (`/opt/dsh-system/dashboard/view.py`,
  бэкап `view.py.bak-pi-order-*`); `launch_pi` без изменений.
- **Русификация PI WEB:** см. `/opt/pi-agent/plugins/language-russian/README.md` (browser-only языковой
  плагин `ru`: 64 namespaces / 1836 строк; включён в `/root/.config/pi-web/config.json`; язык `ru`
  задан дефолтом и enforced через `PI_WEB_DEFAULT_LOCALIZATION` в drop-in `pi-web-server`).
  Pi-ответы по-русски — `/root/.pi/agent/APPEND_SYSTEM.md`; технические имена/модели/контент сессий
  не переводятся (см. README плагина).
- **Живой E2E ремонта DSH:** `/opt/pi-agent/e2e/` (`run_e2e.py`, `README.md`, `E2E-REPORT.md`,
  `results-*.json`, логи `/var/log/pi-agent/e2e/`). Изолированный реальный DSH `dsh-e2e.service`
  (порт 3081, свой `DSH_HOME`, профиль `e2e`); production `dsh.service` не перезапускался
  (MainPID 272619 не менялся). Сценарии A (ops repair), B (watch auto-repair), C (watch → Pi fallback)
  — PASS; в C headless Pi сам поднял DSH через `x1o-dsh-ops`. Стенд — минимальный профиль; боевой
  рестарт production — по отдельному окну.
- **Переход с внутреннего PI WEB API на плагинный при обновлении:** `/opt/pi-agent/PLUGIN_API_MIGRATION.md`.
  Версия `1.202612.4` зафиксирована в `TESTED_PI_WEB_VERSION`; `agent-link health` отдаёт
  `runtime_version`, `bridge_tested_version`, `version_matches` и WARN при расхождении; после
  обновления PI WEB — `test_bridge.py`. Поддерживаемый путь: `pi-sessions` v1 / `pi-session-events` v1
  + Pi extension `dsh-link` с durable inbox/outbox (для multi-turn существующих сессий).
- **root:** подтверждён владельцем 16.12.2026 (Pi/PI WEB остаются root за шлюзом).
- **Фильтр архива:** `pi_list_all()` отдаёт `archived`, `list_sessions()` скрывает архивные Pi-сессии
  (новые процессы; уже запущенный DSH MCP-child увидит фильтр после перезапуска DSH).
- **Секреты по умолчанию (16.12.2026, указание владельца):** Pi получает **все** переменные
  `/run/x1o/secrets.env` наравне с DSH — systemd drop-ins `20-kdbx-secrets.conf` у
  `pi-web-sessiond`/`pi-web-server`, `pi-agent-run` и обёртка CLI `/usr/local/bin/pi`; bash,
  MCP-серверы и подпроцессы наследуют все переменные (сейчас: `JEV_API_KEY`, `DEEPSEEK_API_KEY`,
  `GITHUB_PERSONAL_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`, `ZAI_CODING_KEY`,
  `CC_DASH_PASSWORD`, `DOC_DB_PASS`, `DOC_ADMIN_PASS`). KeePass (`kdbx`) тоже доступен. Значения
  не печатать; проверено: дежурная сессия, новый PI WEB-сеанс, headless CLI `pi`.

## Дополнения 16.12.2026 (Pi = механизм проектов, доска/Jev, все MCP и медиа-сервисы)

- **Pi использует механизм DSH по умолчанию:** проекты `/ai/projects` (инструкции в `<path>/AGENTS.md`
  между маркерами; Pi читает `AGENTS.md` из cwd), постановка 4 пункта, микроплан
  (`ah-x1o-plan-approval`), свежий ревьюер, `board add/doing/done` + `artefact add`, решения только
  через `decide` (Jev §23, `--state-file /var/lib/dsh-system/decisions-state/T-xxxx-<тема>.json`,
  `mode=reuse`, `needs_human` → спросить владельца), `cache find/hit`, `kb`/`books`/`encyclopedia`/
  `memory_save`/`memory_graph`, `route`/`memory_goal`/`dshsys goal/report`, отчёт §35 + §37,
  длинные выводы в файл (§42), `x1o-note`, `x1o-study-lock`/`x1o-resume`. Скиллы Pi:
  `/root/.pi/agent/skills/x1o-project-workflow/SKILL.md`, `x1o-mcp-services/SKILL.md`,
  `x1o-media-ocr-voice/SKILL.md`; AGENTS обновлён (разделы «Все MCP и сервисы», «Проекты и ведение работ»).
- **Все MCP — в Pi по умолчанию:** `/root/.pi/agent/mcp.json` — **16 серверов, 350 инструментов**
  (все connected): `memory-hub` (5), `x1o` (17), `ocr` (8), `markitdown` (1), `archive` (7) — direct;
  `messengers`, `yandex`, `github`, `browser`, `arxiv` — deferred + ключевые read/voice/nav direct;
  `playwright`, `wildberries`, `ozon`, `yandex_market`, `avito`, `aliexpress` — deferred.
  `tool_search` ищет по англоязычным описаниям/именам (`ocr image`, `archive extract`,
  `wildberries wb_search`, `github issues`); разово — `mcp2cli`. Бэкапы — `mcp.json.pre-allmcp-*`,
  `…pre-hybrid-*`. DSH-серверы (15) + memory-hub; `aps` не настроен. Экспозиция — hybrid по Jev
  D-0074 (`needs_human`, 0.61 < 0.70; подтвердить у владельца); D-0076 `local_ocr` 0.77 (правило §28;
  D-0075 `no` — без контекста §28, не применяется); `board comment T-0049`.
- **Сервисы:** OCR — только локально (`ocr` MCP / `x1o-ocr`, §28); видео/аудио — `video-note`
  (GigaAM ru / whisper; транскрипт — вход, дальше разбор); голос — `messengers` `transcribe_voice`/
  `voice_from_chat` (STT) + `send_voice` (piper TTS); документы — `markitdown`/`books`; архивы —
  `archive` (RAR только чтение); почта/Диск — `yandex`; мессенджеры — `messengers`; браузер —
  `browser` (видимый Chrome :98) / `playwright` (headless); GitHub — `github`; маркетплейсы —
  `wildberries`/`ozon`/`yandex_market`/`avito`/`aliexpress`; статьи — `arxiv`.
- **Проверено:** `pi mcp list` 16/16; Pi headless: OCR `photo2.png` (`quality.ok`, 224 символа),
  `video-note` + `transcribe_voice` (`selftest.ogg`, GigaAM, одинаковый текст), `markitdown`,
  `archive_formats` (`rar=true`), `github get_me` (`rukazax`), `yandex mail_folders` (11 папок),
  `messengers_status`; `cache find`, `board show/comment T-0049`, `decide` (D-0075/D-0076);
  Pi видит скиллы `x1o-project-workflow`/`x1o-mcp-services`/`x1o-media-ocr-voice` и проект ECONA ABX
  (в `/var/www/drupal`). `pi-web-sessiond` перезапущен 17:55 (сессии возобновляются; дежурная
  `01a27ee7-9f13-7052-b40d-cce92d1e2d18` подтвердила новые скиллы/MCP/AGENTS); DSH PID 272619 не менялся.
