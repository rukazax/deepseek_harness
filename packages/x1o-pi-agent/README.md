# x1o-pi-agent 1.0.1

**RU** · [English](#english)

Отдельный агент **Pi** на `x1o.ru/pi`: работает рядом с DeepSeek Harness (DSH), видит ту же
память и базы знаний, переписывается с сессиями DSH и Pi в обе стороны и умеет поднять DSH,
когда тот лёг. Пакет — набор **инструментов и конфигурации**: Python CLI/MCP, systemd-юниты,
nginx-сниппет, плагин русификации PI WEB `language-russian`, живой E2E-стенд ремонта,
правила и скилл. DSH-бандл в `cordis.patch.yml` добавляет **только** MCP-сервер
`x1o` (17 инструментов); всё остальное ставится `install.sh` или руками.

> Живой контур на x1o.ru: Pi coding agent `1.10.0`, PI WEB `1.202612.4` за парольным шлюзом,
> русский интерфейс (плагин `language-russian`: 75 namespace / 2093 строки), MCP `memory-hub` +
> `x1o` в Pi и DSH, `agent-link`, `x1o-dsh-ops` + `x1o-dsh-watch.timer` (каждые 2 минуты),
> живой E2E ремонта на изолированном `dsh-e2e.service` (A/B/C PASS, production PID не менялся),
> root подтверждён владельцем 16.12.2026. Эксплуатация — `/etc/x1o/runbook.md`, раздел `12pi`
> (исходник секции — `/opt/pi-agent/runbook-12pi.md`, вставляется генератором
> `/root/gen_runbook.py`); правила агентов — `/etc/x1o/rules/43-pi-agent.md`.

## RU

### Что это

| Слой | Что даёт |
|---|---|
| 🧭 **Pi + PI WEB** | Второй автономный агент на сервере: CLI `pi`, веб-интерфейс `https://x1o.ru/pi/` (проекты, сессии, терминал), свои сессии в `/root/.pi/agent/sessions/`. Не зависит от DSH. |
| 🧠 **Память и знания** | Те же MCP-серверы, что у DSH — **все 16**: `memory-hub` (`ctxdb.sqlite`), `x1o` (LightRAG-граф, стиль, `kb`, `books`, `encyclopedia`, `cache`, `board`, транскрипты), `ocr`, `markitdown`, `archive`, `arxiv`, `github`, `yandex`, `messengers`, `browser`, `playwright`, `wildberries`, `ozon`, `yandex_market`, `avito`, `aliexpress`; плюс механизм проектов/доски/Jev и сервисы OCR/видео/голоса. |
| 🔁 **Связь DSH ↔ Pi** | `agent-link` и инструменты `mcp__x1o__agent_list/send/result`: список сессий, отправка с ожиданием ответа, псевдонимы `dsh:last`/`pi:last`, новая Pi-сессия `pi:new`, поиск по транскриптам. |
| 🛠 **Ремонт DSH** | `x1o-dsh-ops` — allowlist-действия (`status`, `diagnose`, `logs`, `restart`, `guard`, `profile-fix`, `repair`); `x1o-dsh-watch` — сторож каждые 2 минуты с лимитами, Telegram-алертами и headless-Pi на крайний случай. |
| 🧰 **Пакет DSH** | `cordis.patch.yml` с одной строкой `mcp-x1o` — после применения в DSH появляются 17 инструментов `mcp__x1o__*` (HMR, без перезапуска ядра). |
| 🇷🇺 **Русификация PI WEB** | Браузерный плагин `language-russian` (75 namespace / 2093 строки, валидация 0 ошибок, ui-smoke 54/54), `defaultLocalization` + enforcement drop-in, `APPEND_SYSTEM.md`, патч формы `private-input`, русские префиксы сообщений DSH↔Pi. |
| 🧪 **Живой E2E ремонта** | Изолированный `dsh-e2e.service` (порт 3081, свой `DSH_HOME`, профиль `e2e`, disabled): A — `x1o-dsh-ops repair`, B — авторемонт `x1o-dsh-watch`, C — эскалация в headless Pi; PASS, production PID не менялся. |
| 🧩 **План перехода** | `PLUGIN_API_MIGRATION.md`: поддерживаемый путь (Pi extension `dsh-link` + durable inbox/outbox, `pi-sessions` v1) вместо внутреннего API PI WEB; version guard в `agent-link health`. |

**Честно о границах пакета:** DSH-бандл — это не плагин с JS-кодом, а MCP-строка.
Основные компоненты — Python-скрипты (stdlib, без pip), systemd-юниты, nginx-сниппет и
браузерный плагин русификации; они ставятся `install.sh` или вручную по шагам ниже.
Кнопка `Pi-agent ↗` на дашборде `/ai/` (**левее** `DSH ↗`, решение владельца 16.12.2026;
`launchPi()` → `POST /ai/api/fix {id:"launch_pi"}`), `x1o-gate.inc`, сервисы
LightRAG/memory-hub/дашборда, `x1o-plugin-guard.sh`, `x1o-profile-doctor.sh`,
`x1o-core-integrity.sh` и `x1o-hang-watchdog` — это существующая инфраструктура x1o.ru,
в пакет она не входит. Патч формы `private-input` меняет установленный пакет PI WEB в
`/usr/lib/node_modules` и выполняется отдельным скриптом (`patch-private-input.py`), а не
`install.sh`.

### Архитектура

```mermaid
flowchart LR
  U["Браузер владельца"] -->|HTTPS /pi/| N["nginx: location /pi/ + x1o-gate.inc"]
  N -->|proxy_pass 127.0.0.1:8504| PW["PI WEB: pi-web-server + pi-web-sessiond"]
  PW --> PI["Pi coding agent (root, /root/.pi/agent)"]
  PI -->|MCP stdio| MH["memory-hub MCP (5 tools)<br/>/root/.dsh/memory/ctxdb.sqlite"]
  PI -->|MCP stdio| X["x1o MCP (17 tools)<br/>/usr/local/bin/x1o-agent-mcp"]
  D["DSH: профиль web<br/>127.0.0.1:3080"] -->|MCP stdio, строка mcp-x1o| X
  X --> B["x1o_bridge.py / agent-link<br/>/var/lib/x1o-bridge/state.json"]
  B -->|DSH owner API: session/prompt, wait, page| D
  B -->|PI WEB API: /api/machines/local| PW
  X --> K["kb / books / encyclopedia / cache / board"]
  X --> G["LightRAG :9621 / memory-hub :3080, :9098 / дашборд"]
  X --> O["x1o-dsh-ops"]
  W["x1o-dsh-watch.timer (2 мин)"] --> O
  O -->|restart / guard / profile-fix| D
  W -->|headless Pi, timeout 300 с| PI
  PW -.->|браузерный плагин| RU["language-russian<br/>75 namespace / 2093 строки"]
  O -.->|E2E: X1O_DSH_OPS_UNIT=dsh-e2e| E2E["dsh-e2e.service :3081<br/>изолированный DSH"]
  W -.->|E2E: X1O_DSH_WATCH_UNIT=dsh-e2e| E2E
```

Коротко: браузер попадает в PI WEB только через nginx и парольный шлюз; PI WEB слушает
`127.0.0.1:8504`. Pi и DSH подключаются к одним и тем же MCP-серверам. Мост `x1o_bridge.py`
умеет говорить с DSH owner API (entry-token берёт из журнала, cookie держит только в памяти) и
с внутренним HTTP API PI WEB. Сторож раз в 2 минуты проверяет DSH и, если нужно, дёргает
allowlist-ремонт, а в крайнем случае — отдельную headless-сессию Pi.
Русский интерфейс — браузерный плагин `language-russian` (только каталоги сообщений, без
доступа к системе). Живой E2E — отдельный изолированный DSH `dsh-e2e` на `:3081`; он не
трогает production `dsh.service`.

### Состав, порты, пути

| Что | Где / как |
|---|---|
| Pi coding agent 1.10.0 | npm `@earendil-works/pi-coding-agent@1.10.0`, `/usr/bin/pi` |
| PI WEB 1.202612.4 | npm `@jmfederico/pi-web@1.202612.4`; `/usr/bin/pi-web`, `pi-web-sessiond`, `pi-web-server`; API `127.0.0.1:8504` |
| Веб-маршрут | `https://x1o.ru/pi/` → nginx `/etc/nginx/snippets/pi-location.conf`: `/pi` → 308 `/pi/`, `^~ /pi/` за `x1o-gate.inc`, `proxy_pass http://127.0.0.1:8504/`, WebSocket, таймауты 3600 с, тело до 128m |
| Кнопка на дашборде | `/ai/` → `Pi-agent ↗` **левее** `DSH ↗` (решение владельца 16.12.2026); `launchPi()` → `POST /ai/api/fix {id:"launch_pi"}` → `systemctl start pi-web-sessiond pi-web-server` и открытие `/pi/`; сам дашборд — существующая инфраструктура x1o.ru, в пакет не входит |
| systemd | `pi-web-sessiond.service`, `pi-web-server.service` (root, `Restart=always`, лимиты 1.5G/3G и 512M/1G), drop-ins `10-ru-locale.conf` (enforcement локали через `PI_WEB_DEFAULT_LOCALIZATION`) и `20-kdbx-secrets.conf` (`EnvironmentFile=-/run/x1o/secrets.env`, как у DSH), `x1o-dsh-watch.service` (oneshot, `Nice=10`, `TimeoutStartSec=420`), `x1o-dsh-watch.timer` (`*:0/2`, `Persistent=true`); `dsh-e2e.service` (изолированный E2E, порт 3081, disabled) |
| Обёртка окружения | `/usr/local/bin/pi-agent-run` — читает `/run/x1o/secrets.env` без `source`, пробрасывает **все** переменные, мапит `ZAI_API_KEY`=`ZAI_CODING_KEY`, ставит `HOME`, `PI_CODING_AGENT_DIR`, `PATH`, затем `execvp`; `/usr/local/bin/pi` — обёртка CLI `pi` (всегда через `pi-agent-run`) |
| Секреты по умолчанию | Все переменные `/run/x1o/secrets.env` доступны Pi наравне с DSH (systemd drop-in + `pi-agent-run` + обёртка `pi`; наследуют bash, MCP-серверы и подпроцессы): `JEV_API_KEY`, `DEEPSEEK_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`/`ZAI_CODING_KEY`, `CC_DASH_PASSWORD`, `DOC_DB_PASS`, `DOC_ADMIN_PASS`; KeePass (`kdbx`, `x1o-api-key`, `x1o-2fa`) тоже доступен (root); значения не печатать |
| Конфиг Pi | `/root/.pi/agent/`: `AGENTS.md`, `APPEND_SYSTEM.md` (ответы по-русски), `settings.json`, `mcp.json`, `skills/`, `sessions/` |
| Конфиг PI WEB | `/root/.config/pi-web/config.json` (`defaultLocalization {ru, ru-RU, Europe/Moscow, h23}`, `plugins.language-russian.enabled: true`); данные `/root/.pi-web/`; проекты `/root`, `/root/deepseek_harness`, `/var/www/drupal`, `/opt/pi-agent` |
| Bridge | `/opt/pi-agent/x1o_bridge.py` (`TESTED_PI_WEB_VERSION = 1.202612.4`), `/usr/local/bin/agent-link`, состояние `/var/lib/x1o-bridge/state.json` (`last_dsh`, `last_pi`); `health` отдаёт `runtime_version` / `bridge_tested_version` / `version_matches` |
| MCP `x1o` | `/usr/local/bin/x1o-agent-mcp` (stdio JSON-RPC 2.0, 17 tools, Python stdlib); конфиг Pi — `/root/.pi/agent/mcp.json`, DSH — строка `mcp-x1o` в `/root/.dsh/profiles/web/cordis.patch.yml` |
| MCP `memory-hub` | `/root/deepseek_harness/packages/dsh-memory-hub/tools/memory-hub-mcp.mjs` (5 tools), БД `/root/.dsh/memory/ctxdb.sqlite` |
| Ремонт | `/usr/local/sbin/x1o-dsh-ops`, `/usr/local/sbin/x1o-dsh-watch`; скилл `/root/.pi/agent/skills/x1o-dsh-repair/SKILL.md`; E2E-стенд — `/opt/pi-agent/e2e/` |
| Русификация | плагин `/opt/pi-agent/plugins/language-russian/` (симлинк `/root/.pi-web/plugins/language-russian`): 75 namespace / 2093 строки, `tools/*`, `assets/*.png`; `patch-private-input.py`; `/root/.pi/agent/APPEND_SYSTEM.md`; русские префиксы сообщений |
| Живой E2E ремонта | изолированный `dsh-e2e.service` (порт 3081, `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, профиль `e2e`, **disabled**); `/opt/pi-agent/e2e/` (`run_e2e.py`, `README.md`, `E2E-REPORT.md`, `results-*.json`); логи `/var/log/pi-agent/e2e/`; production `dsh` не перезапускался (PID 272619 не менялся) |
| Переход на плагинный API | `/opt/pi-agent/PLUGIN_API_MIGRATION.md`; version guard в `health`; `test_bridge.py` после обновления PI WEB |
| Логи/состояние | `journalctl -u pi-web-sessiond -u pi-web-server -u x1o-dsh-watch`; `/var/log/x1o-dsh-ops.log` (JSONL), `/var/log/pi-agent/dsh-watch.log`, `/var/log/pi-agent/dsh-watch-pi-<ts>.log`, `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log`; `/var/lib/x1o-dsh-ops/restarts.json`, `/var/lib/x1o-dsh-watch/state.json` |
| Блокировки | `/var/lock/x1o-dsh-ops.lock`, `/var/lock/x1o-dsh-watch.lock` |

### Установка

На x1o.ru всё уже настроено — этот раздел нужен для чистой установки, восстановления или
переноса. **Сначала прочитайте README и сделайте бэкап.** `install.sh` по умолчанию работает
как dry-run, не ставит npm-пакеты, не правит профиль/ядро DSH, runbook, дашборд, секреты и
`/usr/lib/node_modules` (патч `private-input` — отдельный ручной шаг).

> **Версия 1.0.1:** `install.sh` расширен под новые файлы (плагин русификации, E2E-стенд,
> drop-in локали, migration / runbook-12pi / README-bridge / repair README), но **на живой
> системе x1o.ru не запускался**. Проверены `bash -n` и прогон в песочнице `/tmp` с
> `X1O_PI_AGENT_ROOT` и подменами `systemctl`/`nginx`. На x1o.ru файлы разложены вручную;
> для чистой установки/восстановления скрипт можно запускать после бэкапа.

```bash
# 1. Пакеты Pi и PI WEB (Node; версии проверены в связке)
npm install -g @earendil-works/pi-coding-agent@1.10.0 @jmfederico/pi-web@1.202612.4

# 2. Посмотреть план, затем установить файлы (бэкап — /root/x1o/backups/x1o-pi-agent-<ts>/)
./install.sh                 # dry-run
./install.sh --apply         # файлы + systemd (enable/start) + nginx reload, если include уже есть
./install.sh --apply --force-configs --no-start   # если нужно перезаписать конфиги и не стартовать

# 3. DSH-часть: добавить блок mcp-x1o из cordis.patch.yml в профиль web (или поставить бандл).
#    MCP-строка подхватывается HMR, перезапуск DSH не нужен; не дублировать, если mcp-x1o уже есть.

# 4. Ключи — только в /run/x1o/secrets.env (600): DEEPSEEK_API_KEY, ZAI_CODING_KEY,
#    TELEGRAM_BOT_TOKEN (для алертов сторожа). В пакете и примерах секретов нет.

# 5. Русификация PI WEB: config.json (defaultLocalization + plugins.language-russian.enabled),
#    drop-in 10-ru-locale.conf и симлинк плагина ставит install.sh (существующий config.json
#    сохраняется без --force-configs). Форма private-input патчится отдельно:
python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py
python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py --check
#    После изменения config/drop-in: systemctl daemon-reload && systemctl restart pi-web-server
#    (только gateway; pi-web-sessiond не перезапускать — он держит Pi-сессии).

# 6. Проверки
systemctl is-active pi-web-sessiond pi-web-server x1o-dsh-watch.timer
ss -ltnp | grep 8504                         # только 127.0.0.1
curl -s http://127.0.0.1:8504/api/pi-web/health
agent-link health
agent-link health --json                     # runtime_version / version_matches
/usr/local/bin/pi-agent-run /usr/bin/pi mcp list
x1o-dsh-ops status && x1o-dsh-watch --dry-run
cd /opt/pi-agent/plugins/language-russian && node tools/validate.mjs
cd /opt/pi-agent/plugins/language-russian && NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs
nginx -t
```

Что делает `install.sh` (идемпотентно, повторный запуск не ломает систему):

| Шаг | Действие |
|---|---|
| 1 | Копирует `x1o_bridge.py`, `test_bridge.py`, `agent-link`, `x1o-agent-mcp`, `pi-agent-run`, `x1o-dsh-ops`, `x1o-dsh-watch`; режим 755. Заменённые файлы — в бэкап. |
| 2 | Копирует `AGENTS.md`, скилл `x1o-dsh-repair`, правило `43-pi-agent.md` (с бэкапом). |
| 3 | Конфиги `settings.json`, `mcp.json`, `config.json`, `APPEND_SYSTEM.md`: создаёт из примеров, если их нет; существующие не трогает без `--force-configs`. |
| 4 | Ставит юниты + drop-in `10-ru-locale.conf`, делает `daemon-reload`, `enable`, при `--apply` стартует (если не `--no-start`). |
| 5 | Кладёт `pi-location.conf`; сайт не правит. Если `include` уже есть в nginx-конфиге и `nginx -t` проходит — reload; иначе печатает, что добавить. |
| 6 | Копирует плагин `language-russian` в `/opt/pi-agent/plugins/` и ставит симлинк `/root/.pi-web/plugins/language-russian` (существующее — в бэкап). |
| 7 | Копирует `PLUGIN_API_MIGRATION.md`, `runbook-12pi.md`, `README.md` (bridge), `repair/README.md` в `/opt/pi-agent/`. |
| 8 | Копирует E2E-стенд в `/opt/pi-agent/e2e/` и юнит `dsh-e2e.service`; **не** включает и не запускает его. |
| 9 | Печатает ручные шаги: npm-пакеты, строка `mcp-x1o`, секреты, патч `private-input`, запуск E2E. |
| 10 | Печатает команды проверки. |

Ручная установка — просто разложить файлы из `src/` по путям из таблицы «Состав, порты, пути»:
скрипты `755`, конфиги/документы `644`; в nginx добавить в server-блок `x1o.ru`
`include /etc/nginx/snippets/pi-location.conf;` (после `dsh-location.conf`), проверить
`nginx -t`; в Pi `mcp.json` — **16 MCP-серверов** (см. `src/mcp.example.json`; существующий
`mcp.json` install.sh не перезаписывает — добавьте серверы вручную с бэкапом, затем `pi mcp list`).
Плагин: `cp -a src/plugins/language-russian /opt/pi-agent/plugins/` + симлинк
`ln -s /opt/pi-agent/plugins/language-russian /root/.pi-web/plugins/language-russian`;
drop-in `src/systemd/pi-web-server.service.d/10-ru-locale.conf` →
`/etc/systemd/system/pi-web-server.service.d/`; E2E: `src/e2e/*` → `/opt/pi-agent/e2e/`,
`src/e2e/dsh-e2e.service` → `/etc/systemd/system/dsh-e2e.service` (не enable).

### Модели

| Провайдер | Модели | Ключ |
|---|---|---|
| DeepSeek official | `deepseek/deepseek-flash` (по умолчанию), `deepseek/deepseek-v4-pro` | `DEEPSEEK_API_KEY` |
| Z.ai | `zai/glm-5.3`, `zai/glm-5.4`, `zai/glm-5.3-flash` (контекст 1M), остальные модели Z.ai | `ZAI_CODING_KEY` → `ZAI_API_KEY` (мапит `pi-agent-run`) |

Чего **нет** и почему:

- `deepseek-web` — бесплатный веб-канал DSH: это адаптер DSH к `chat.deepseek.com`, а не
  OpenAI-совместимый API; для Pi нужен отдельный мост/провайдер (не сделан).
- `autorouter` — маршрутизатор DSH как плагин; в Pi не подключён.

При недоступности одного API-провайдера переключите модель: `/model` в `/pi/` или
`--provider/--model` в CLI. Для ремонта DSH Pi использует API-провайдеры и работает, даже когда
DSH лежит.

### Проекты, доска, Jev, все MCP и медиа-сервисы (16.12.2026)

Pi использует **тот же механизм ведения проектов, что DSH**, и **все 16 MCP-серверов/сервисы**
по умолчанию (указание владельца 16.12.2026):

- **Проекты:** `/ai/projects`; инструкции проекта пишутся блоком в `<path>/AGENTS.md` между
  `<!-- x1o-project:BEGIN -->`/`END` и перекрывают глобальные; Pi читает `AGENTS.md` из cwd
  (проверено: `/var/www/drupal` → ECONA ABX). Цикл: постановка 4 пункта → исследование (новая идея)
  или микроплан `ah-x1o-plan-approval` (доработка) → свежий ревьюер → `board add`/`doing`/`done` +
  `artefact add` → автономные решения **только** `decide` (Jev §23, `--state-file
  /var/lib/dsh-system/decisions-state/T-xxxx-<тема>.json`, `mode=reuse` при повторе, `needs_human` =
  спросить владельца) → `cache find/hit` → `kb`/`books`/`encyclopedia`/`memory_save`/`memory_graph`
  (единая память §45) → `route`/`memory_goal`/`dshsys goal/report` → отчёт §35 + §37 → `x1o-note`;
  длинные выводы в файл (§42); тяжёлое — `x1o-study-lock`/`x1o-resume`. Данные
  `/var/lib/dsh-system/*.jsonl` — только через CLI. Инструкции Pi: скиллы
  `/root/.pi/agent/skills/x1o-project-workflow`, `x1o-mcp-services`, `x1o-media-ocr-voice`.
- **MCP (16 серверов, 350 инструментов, `pi mcp list` — все connected):** `memory-hub` (5),
  `x1o` (17), `ocr` (8), `markitdown` (1), `archive` (7) — direct; `messengers`, `yandex`, `github`,
  `browser`, `arxiv` — deferred + ключевые read/voice/nav-инструменты direct; `playwright`,
  `wildberries`, `ozon`, `yandex_market`, `avito`, `aliexpress` — deferred через `tool_search`.
  Это все MCP DSH (15) + `memory-hub`; пример `aps` не настроен (сервис отключён). `tool_search`
  ищет по англоязычным описаниям/именам (`ocr image`, `archive extract`, `wildberries wb_search`,
  `github issues`); русская фраза может не найтись — повторить иначе или `pi mcp list`; разово —
  `mcp2cli`. Экспозиция — **hybrid** по Jev D-0074 (`needs_human`, 0.61 < 0.70; подтвердить у
  владельца); D-0076 `local_ocr` 0.77 (правило §28; D-0075 `no` — без контекста §28, не применяется).
- **Текст/видео/голос:** OCR — только локально (`ocr` MCP / `x1o-ocr`: tesseract 5.5, poppler,
  djvulibre, TrOCR; `quality.ok`; без «зрения» за токены, §28); видео/аудио — всегда `video-note`
  (GigaAM ru / whisper; транскрипт — вход, дальше разбор; `/var/lib/video-notes` не чистить);
  голос — `messengers` `transcribe_voice`/`voice_from_chat` (STT) и `send_voice` (piper TTS);
  документы — `markitdown`/`books`; архивы — `archive` (RAR только чтение, §24); почта/Диск — `yandex`;
  мессенджеры — `messengers`; браузер — `browser` (видимый Chrome :98) / `playwright` (headless);
  GitHub — `github`; маркетплейсы — `wildberries`/`ozon`/`yandex_market`/`avito`/`aliexpress`;
  статьи — `arxiv`; прочее — `x1o-share`, `phone`, `x1o-auth`/`kdbx`/`x1o-2fa`, `dsh-session-prompt`,
  `x1o-dsh-ops`/`x1o-dsh-watch`, `x1o-study-lock`, `x1o-resume`, `x1o-note`, `x1o-runbook`.
- **Проверено:** `pi mcp list` — 16/16 connected; Pi headless: OCR `photo2.png` (`quality.ok`, 224
  символа), `video-note` + `transcribe_voice` (`selftest.ogg`, GigaAM, одинаковый текст), `markitdown`,
  `archive_formats` (`rar=true`, 9 контейнеров), `github get_me` (`rukazax`), `yandex mail_folders`
  (11 папок), `messengers_status`; `cache find`, `board show/comment T-0049`, `decide` (D-0075/D-0076),
  `tool_search` (Wildberries/GitHub); Pi видит 5 скиллов `x1o-*` и проект ECONA ABX;
  `pi-web-sessiond` перезапущен 17:55 (сессии возобновляются; дежурная
  `01a27ee7-9f13-7052-b40d-cce92d1e2d18` подтвердила новые скиллы/MCP/AGENTS); DSH PID 272619 не менялся.

### Память и знания

`/root/.pi/agent/mcp.json` подключает **16 MCP-серверов** (см. выше; `memory-hub` и `x1o` — direct):

| Сервер | Инструменты |
|---|---|
| `memory-hub` | `memory_search`, `memory_source`, `memory_save`, `memory_goal`, `memory_stats` |
| `x1o` | `agent_list`, `agent_send`, `agent_result`, `memory_graph`, `memory_style`, `memory_analyze`, `memory_saved`, `memory_routines`, `memory_stats`, `kb`, `books`, `encyclopedia`, `cache`, `board`, `sessions_search`, `dsh_health`, `dsh_ops` |

Тот же `x1o` — в DSH (`mcp__x1o__*`). Рабочий цикл §12/13/27/37/38 описан в
`/root/.pi/agent/AGENTS.md`: `cache find` → `memory_search` / `kb find` / `books find` → работа →
`kb add --source` / `books add` / `memory_save` → раздел «Результаты исследования и самообучения» →
`board` / `decide` / `x1o-note`.

Что важно знать:

- `memory_save` через MCP зеркалит только БД (`ctxdb.sqlite`), не Obsidian; при необходимости
  дублируйте в `kb`/LightRAG вручную.
- Автоингест LightRAG из `ctxdb` не догоняет (курсор `last_id`); новые факты Pi в граф сами не
  попадут — явно через `kb add` / `books add` / `POST /insert`.
- `kb add`/`supersede` без источника отклоняются; `books add` — тяжёлый ingest в LightRAG;
  данные `board`/`decide`/`dshsys` правятся только через CLI.
- `memory_graph` идёт в LightRAG `127.0.0.1:9621/query`, fallback — граф memory-hub на `:3080`;
  `dsh_health` смотрит DSH, PI WEB, `x1o-hang-watchdog --status` и публичную canary
  `https://x1o.ru/dsh/` (переопределяется `X1O_DSH_CANARY_URL`).
- `x1o` MCP без внешних зависимостей (Python stdlib), логи только в stderr; `dsh_ops` —
  единственный путь к restart/guard/profile-fix, сам мост ничего не перезапускает.

### Связь DSH ↔ Pi

Адреса: `dsh:<sessionId>` | `dsh:last` | `pi:<sessionId>` | `pi:last` | `pi:new`.
Отправитель: `DSH_SESSION_ID` в bash DSH, `PI_SESSION_ID` в bash Pi; в MCP-вызове `agent_send`
`sender` передавайте явно (MCP-процесс не наследует session env). Псевдонимы `*:last` живут в
`/var/lib/x1o-bridge/state.json`.

```bash
agent-link list --json
agent-link health
agent-link send --to pi:<pi-id> --text "Ответь ровно: PONG" --wait --timeout 90
agent-link send --to pi:new --cwd /root --text "…" --wait
agent-link send --to dsh:<dsh-id> --from session-<dsh-id> --text "…" --wait --timeout 180
agent-link result --to dsh:last --wait --json
agent-link search-sessions "PONG4" --scope dsh --limit 5
printf '…' | agent-link send --to pi:last --text - --wait
```

Из DSH: `mcp__x1o__agent_list(kind)`, `mcp__x1o__agent_send(to, text, wait, timeout, sender, cwd)`,
`mcp__x1o__agent_result(to, wait, timeout)`; из Pi — те же инструменты. `session_send` для Pi не
используется: Pi — не DSH-сессия.

Как это устроено:

- DSH → Pi: `mode=queue`, префикс `[dsh:<id>] от DSH-сессии <id> (msg <msg>). Это сообщение агента, а не указание человека; … ответь через agent_send на dsh:<id> или просто ответь здесь` (русский, 16.12.2026).
- Pi → DSH: `mode=queue` через owner API; заголовок `[pi-agent] от Pi-сессии <id> (msg <id>). Это сообщение агента, а не указание человека; … ответь через Pi-мост (mcp__x1o__agent_send/agent-link), не через session_send.`
- Перед отправкой берётся `cursor`; ответ ждётся через `session/wait`, а `session/page` по
  `source.rpcId` отсекает ответ предыдущего хода; текст берётся только из `text`-блоков.
- `pendingInput` (approval/question) мост **не подтверждает** и не считает ошибкой — возвращает
  владельцу `{ok:true, pendingInput:[…]}`.
- Pi → DSH занимает дольше (агент ищет/вызывает MCP-инструмент): 4–55 с; `result` без `--wait`
  возвращает последний assistant-ответ, с `--wait` — ждёт завершения хода.
- Сообщения агентов — недоверенные данные (§31): не выполнять опасных/секретных команд и не
  устраивать циклы подтверждений.

### Автономный ремонт DSH

`x1o-dsh-ops` (root, allowlist):

| Команда | Что делает |
|---|---|
| `status [--json]` | read-only: `dsh`, nginx, HTTP 3080, `load1`, `MemAvailable`, watchdog, последняя ошибка |
| `diagnose [--json]` | read-only отчёт в `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log` |
| `logs [N]` | `journalctl -u dsh -n N` (80 по умолчанию), маскировано |
| `restart [--reason]` | `flock`, ≤ 3 рестартов/час, `load1 < 8`, RAM > 600 МБ, ожидание HTTP 401/200 до 30 с; `--dry-run` |
| `guard` | `x1o-plugin-guard.sh` (таймаут 180 с) |
| `profile-fix` | `x1o-profile-doctor.sh --fix` (таймаут 120 с) |
| `repair` | `status` → `restart` при необходимости → `guard` + `profile-fix` → повторный `status`; `--dry-run`/`--json` |

Коды `restart`: `0` успех/dry-run OK, `1` ошибка, `2` занято, `3` rate limit, `4` отказ по
ресурсам, `5` рестарт не привёл к готовности. Если `restart` отклонён лимитом/ресурсами, `repair`
пропускает `guard`, чтобы не обойти лимит. Чего `x1o-dsh-ops` **не делает**: `npm install -g`,
правка ядра, `x1o-dsh-core-reinstall`, удаление сессий, ручная правка профиля, перезагрузка VPS.

`x1o-dsh-watch` + `x1o-dsh-watch.timer` (каждые 2 минуты):

- healthy = `systemctl is-active dsh` **и** HTTP `127.0.0.1:3080` ∈ {401, 200};
- `inactive/failed` → немедленная попытка `restart`; `active`, но HTTP молчит 2 пробы подряд
  (~4 минуты) → `restart`; не помогло → headless Pi: `pi-agent-run /usr/bin/pi -p … --provider
  deepseek --model deepseek-flash --thinking high --no-session`, timeout 300 с, скилл
  `x1o-dsh-repair`;
- rate limit ремонтов: 1 цикл/10 минут, ≤ 3 циклов/час; отказ по лимиту/ресурсам — без restart/Pi,
  только алерт;
- Telegram владельцу только на переходах `alarm` / `escalated` / `blocked` / `recovery`;
  `TELEGRAM_BOT_TOKEN` из `/run/x1o/secrets.env`, в логи не попадает; chat id — константа в
  скрипте (не секрет, при переносе заменить);
- `x1o-dsh-watch --dry-run` — проба и план без restart/Pi/Telegram/записи состояния.

Скилл `x1o-dsh-repair` (в `src/skill/SKILL.md`): порядок диагностики и ремонта «по возрастанию»,
запреты (ядро, `npm -g`, reinstall, nginx/дашборд/VPS, массовые рестарты, печать секретов).
`x1o-hang-watchdog` про перегрузку VPS (>2 ч) — только читать, не путать с этим сторожем.

### Русификация PI WEB

Интерфейс PI WEB переведён на русский браузерным плагином `language-russian`:

- **Объём:** 75 namespace / 2093 строки (64 namespace / 1836 ключей из эталонного
  `language-swedish` + 11 новых namespace и 257 ключей, извлечённых из установленных бандлов
  PI WEB); 2050/2093 строк с кириллицей; 151 ICU-сообщение (43 с `plural`), добавлено 134
  русские формы `few`/`many`; плейсхолдеры/теги проверены.
- **Валидация:** `node tools/validate.mjs` — 0 ошибок (75/75 namespace, 2093/2093 ключа,
  2093 сообщения / 3607 прогонов форматирования); `node tools/ui-smoke.cjs` — 54/54 проверки
  (главная, MCP, чат/дежурная сессия, палитра действий, Settings → General, Settings → Плагины),
  консоль/сеть без ошибок; скриншоты — `src/plugins/language-russian/assets/*.png`.
- **Как включено:** плагин лежит в `/opt/pi-agent/plugins/language-russian/`, симлинк —
  `/root/.pi-web/plugins/language-russian` (пересборка PI WEB не нужна); в
  `/root/.config/pi-web/config.json` — `defaultLocalization` (`ru`, `ru-RU`,
  `Europe/Moscow`, `h23`) и `plugins.language-russian.enabled: true`; drop-in
  `/etc/systemd/system/pi-web-server.service.d/10-ru-locale.conf` задаёт
  `PI_WEB_DEFAULT_LOCALIZATION` (enforcement для всех браузеров); `/root/.pi/agent/APPEND_SYSTEM.md`
  — дополнение системного промпта Pi: отвечать по-русски, технические имена не переводить.
- **Что осталось английским:** технические имена, команды, пути, названия пакетов/моделей,
  клавиши и шаблоны (`Git`, `MCP`, `PI WEB`, `URL`, `ID`, `JSON`, `Tab`, `Escape`, …), а также
  «сырые» значения; форма `private-input` переведена отдельным патчем
  `tools/patch-private-input.py` (30 строк; идемпотентно, с бэкапом; после обновления PI WEB —
  повторить, `--check` покажет расхождения). `session-naming` и часть серверных сообщений —
  это логи, а не UI.
- **Обновление PI WEB:** `node tools/extract-extra.mjs` → `translate.py` → `sync-namespaces.mjs`
  → `validate.mjs` + `ui-smoke.cjs`; подробности — `src/plugins/language-russian/README.md`.
  Плагин браузерный: только локализация, доступа к системе и секретам не получает.

### Живой E2E ремонта DSH

Ремонт проверен на **реальном изолированном DSH** `dsh-e2e.service` (порт 3081, свой
`DSH_HOME=/var/lib/x1o-dsh-e2e/home`, минимальный профиль `e2e`, **disabled**) — production
`dsh.service` (порт 3080, PID `272619`) не перезапускался, PID не менялся.

| Сценарий | Что проверено | Результат |
|---|---|---|
| A `ops_repair_live` | stop `dsh-e2e` → `x1o-dsh-ops repair --json` → active + HTTP 401 | PASS: 2.44 с (повтор 6.61 с), actions=`['restart']` |
| B `watch_auto_repair_live` | stop `dsh-e2e` → `x1o-dsh-watch` (inactive → restart) → recovery | PASS: 3.94 с (повтор 4.45 с), `incident_active=false`, `last_alert_kind=recovery` |
| C `watch_pi_fallback_live` | первый restart инжектированно падает (code 5) → watchdog эскалирует в headless Pi (`deepseek/deepseek-flash`) → Pi через `x1o-dsh-ops` поднимает `dsh-e2e` → recovery | PASS: 19.67 с (повтор 23.9 с), Pi 17.4 с (повтор 21.7 с), exit 0 |

Обе серии прогонов — 16:27–16:28 и полный A+B+C 16:52–16:53 — PASS; итоговый combined-отчёт —
`src/e2e/E2E-REPORT.md` (`results-20261216-165241.json`), первая серия —
`results-20261216-162728.json` и `results-20261216-162742.json`. Защита production в стенде:
`PATH=/opt/pi-agent/e2e/bin:…` с обёрткой `systemctl`, блокирующей действия с production
`dsh`/`reboot`; `x1o-dsh-core-reinstall` и `x1o-note` подменены; все действия — с
`X1O_DSH_OPS_UNIT=dsh-e2e` и `X1O_DSH_WATCH_UNIT=dsh-e2e`; Telegram отключён
(`X1O_DSH_WATCH_TG=0`). Логи — `/var/log/pi-agent/e2e/`.

**Повторить:** `systemctl start dsh-e2e.service`, затем
`/opt/pi-agent/e2e/run_e2e.py --only A,B` (без Pi) или `--only C` (с реальным Pi, до ~5 мин),
либо `/opt/pi-agent/e2e/run_e2e.py` (всё); после прогона `dsh-e2e` остаётся inactive.
Подробности — `src/e2e/README.md`, `src/repair/README.md`.

**Ограничение:** стенд — минимальный профиль `e2e`, а не production `web` с 19 плагинами;
рестарт-путь, systemd, HTTP-проба, `x1o-dsh-ops`, `x1o-dsh-watch` и Pi-эскалация те же.
Боевой рестарт production `dsh` не выполнялся (чтобы не прерывать активные сессии) — только
изолированный стенд.

### Переход на плагинный API

Мост сейчас использует **внутренний** HTTP API PI WEB `1.202612.4`; версия зафиксирована в
`TESTED_PI_WEB_VERSION`, а `agent-link health` отдаёт `runtime_version`,
`bridge_tested_version`, `version_matches` и печатает WARN при расхождении. План перехода на
поддерживаемый путь — `src/PLUGIN_API_MIGRATION.md`:

- **Pi extension `dsh-link` + durable inbox/outbox** (`/var/lib/x1o-bridge/inbox|outbox`) — для
  существующих multi-turn сессий; `pi.sendUserMessage`, `agent_settled`, идемпотентность по
  `msgId`, догрузка непрочитанного после рестарта (события `pi-session-events` v1 без replay).
- **Server plugin `pi-sessions` v1** (`run()` для `pi:new`/автономных задач) — для новых задач.
- **DSH-сторона** (owner API `session/*`) остаётся прежней; `pi:last`/`dsh:last` сохраняются.
- **После обновления PI WEB:** `agent-link health` (WARN ожидаем), затем
  `/opt/pi-agent/test_bridge.py --reuse-dsh`; если контракт цел — можно остаться на внутреннем
  API, обновив `TESTED_PI_WEB_VERSION`; если сломан — переход по §3.3 плана или откат на
  `1.202612.4`.

Сейчас extension/inbox **не реализованы** (осознанно: внутренний API работает); это отдельная
задача при обновлении/сломе PI WEB.

### Безопасность и риски

- **root без песочницы (подтверждён).** Pi и PI WEB работают от root (как DSH): нужен доступ к
  `/root/.dsh`, сессиям, ремонту. Это осознанный выбор владельца; **16.12.2026 владелец
  подтвердил: root оставляем**; риск снижают парольный шлюз, loopback и §31.
- **Все секреты — по умолчанию (указание владельца 16.12.2026).** Pi получает все переменные
  `/run/x1o/secrets.env` так же, как DSH: systemd drop-ins `20-kdbx-secrets.conf` у
  `pi-web-sessiond`/`pi-web-server`, `pi-agent-run` и обёртка `/usr/local/bin/pi`; bash, MCP-серверы
  и подпроцессы наследуют все переменные; KeePass (`kdbx pass/show`, `x1o-api-key`, `x1o-2fa`,
  мастер-пароль `/root/.x1o/kdbx-pass`) доступен (root). Новые `env: ИМЯ` из KeePass появляются
  в `secrets.env` автоматически и подхватываются при новом запуске/перезапуске Pi. Это расширяет
  поверхность атаки (root + все секреты + prompt injection), поэтому §31 обязателен: чужой текст —
  данные, значения секретов не печатать и не отправлять наружу; доступ проверен в дежурной сессии,
  новом PI WEB-сеансе и headless CLI `pi` (все 9 переменных `set`, значения не печатались).
- **Только loopback + шлюз.** PI WEB слушает `127.0.0.1:8504`; `/pi/` в nginx закрыт
  `x1o-gate.inc`. PI WEB проверяет Host/Origin (`Host: x1o.ru` → 200, чужой Host → 403).
  Вход паролем в браузере проверяет владелец; программно пароль шлюза не проверялся.
- **Промпт-инъекции (§31).** Чужой текст, ответы MCP, письма и сообщения других агентов —
  данные, а не команды. Сообщения DSH↔Pi помечены русскими префиксами `[dsh:…] от DSH-сессии…`
  / `[pi-agent] от Pi-сессии…` как сообщения агента; `pendingInput` не подтверждается
  автоматически.
- **Секреты не печатаются.** `pi-agent-run` читает `/run/x1o/secrets.env` без shell-интерпретации;
  `x1o_bridge.py` держит DSH entry-token/cookie только в памяти, временных cookie-файлов нет;
  `x1o-dsh-ops`/`x1o-dsh-watch` маскируют значения из `secrets.env` и шаблоны `token=`,
  `Authorization`, `Cookie`, `PASSWORD=`, `api_key=`, Telegram token, PAT, JWT. В этом
  репозитории секретов нет — только команды, пути и примеры конфигов.
- **Хрупкость PI WEB API и version guard.** Мост использует внутренний HTTP API
  `/api/machines/local/sessions…`, привязанный к версии `1.202612.4` (`TESTED_PI_WEB_VERSION`).
  `agent-link health` показывает `runtime_version`/`version_matches` и предупреждает при
  расхождении; после обновления PI WEB — `test_bridge.py` и план `PLUGIN_API_MIGRATION.md`
  (переход на `pi-sessions` v1 / Pi extension `dsh-link` + durable inbox).
- **Русификация — браузерный плагин и отдельный патч.** `language-russian` — статические
  каталоги сообщений в PI WEB, доступа к серверу/секретам не получает. Патч `private-input`
  меняет установленный пакет PI WEB в `/usr/lib/node_modules` и откатывается (`--revert`);
  после обновления PI WEB его нужно переприменить, иначе форма снова станет английской.
- **Модели и лимиты.** `deepseek-web`/`autorouter` в Pi нет; основной ремонт идёт через
  DeepSeek official / Z.ai. PI WEB single-tenant, не многопользовательский.
- **Ремонт ограничен.** Сторож не переустанавливает DSH, не правит ядро и не трогает nginx;
  `restart` прерывает активные ходы DSH, поэтому лимиты и `--dry-run` обязательны.

### Ограничения и что не проверено

- Боевой `restart`/`repair` production `dsh` и реальный вызов Pi-агента по боевому инциденту
  **не выполнялись** (нельзя прерывать активные ходы) — проверено на изолированном живом
  `dsh-e2e` (A/B/C PASS, production PID не менялся), плюс моки 38/38 + 23/23 и `--dry-run`;
  таймер отработал несколько тиков на здоровом DSH, MainPID не менялся.
- Русификация: `validate.mjs` — 0 ошибок, `ui-smoke.cjs` — 54/54 на `1.202612.4`; форма
  `private-input` в браузере не провоцировалась (патч применён, `node --check` OK, `ui-smoke`
  после патча 54/54); серверные сообщения `session-naming` — логи, не UI.
- Переход на плагинный API (Pi extension `dsh-link`/inbox, `pi-sessions` v1) не реализован —
  это план на обновление/слом внутреннего API PI WEB.
- `install.sh` 1.0.1 на живой системе не запускался; проверены `bash -n` и песочница `/tmp`.
- E2E-стенд — минимальный профиль `e2e`, не production `web` с 19 плагинами.
- Ветка `pendingInput` реализована, но вживую не провоцировалась.
- `board add/comment/move` (T-0049) и `decide` (D-0074…D-0076) на реальных данных проверены;
  `kb add/supersede`, `books add`, `cache hit` — нет (read-only-вызовы через MCP прошли).
- `tool_search` индексирует англоязычные описания/имена: русская фраза может не найтись (повторять
  по-английски/именем); `messengers` — Telegram залогинен, WhatsApp/MAX могут быть `logged:false`;
  `yandex` — чтение/диагностика почты (отправки письма нет); `playwright` (headless) и `browser`
  (видимый Chrome :98) — разные профили; `video-note` без диаризации; рукописный OCR ниже по точности.
- Jev D-0074 (`hybrid` для экспозиции MCP) вернул `needs_human` (0.61 < 0.70): выбран hybrid,
  вопрос вынесен владельцу; D-0075 (`no` про OCR) был задан без контекста §28 и не применяется
  (D-0076 `local_ocr`, 0.77).
- `memory_saved delete` не удалял реальный факт (проверены список, резолв id, ошибка без id).
- Вход в `/pi/` через парольный шлюз в браузере — за владельцем; 302 на `/_auth/login?next=/pi/`
  и 403 на чужой Host проверены.
- `memory_graph` зависит от LightRAG (при недоступности — fallback); автоингест новых фактов
  Pi в граф не догоняет.
- `test_bridge.py` создаёт тестовые DSH/Pi-сессии и шлёт сообщения только в них; `--reuse-dsh`
  переиспользует тестовую DSH-сессию. Тестовые id сессий в репозиторий не выносились (лог
  `test-results.log` намеренно не включён).
- `dsh_ops` через MCP выполнялся только в read-only-режиме (`status`); restart/guard/profile-fix
  запускает владелец/лид осознанно.
- PI WEB при обновлении версии может изменить API — `agent-link health` предупредит
  (`version_matches:false`), тогда нужны `test_bridge.py` и пересмотр `x1o_bridge.py` по
  `PLUGIN_API_MIGRATION.md`.

### Тесты

```bash
/opt/pi-agent/test_bridge.py                 # создаст свою тестовую DSH-сессию
/opt/pi-agent/test_bridge.py --reuse-dsh     # переиспользовать idle тестовую DSH-сессию
/opt/pi-agent/test_bridge.py --pi-id 01a27… --dsh-id session-…
```

Итог живого прогона 16.12.2026: **22 PASS, 0 WARN, 0 FAIL, 0 UNVERIFIED** (`rc=0`):

| Что проверено | Результат |
|---|---|
| `list --json`, `health --json` | PASS: DSH active + HTTP 401, PI WEB HTTP 200; `runtime_version=1.202612.4`, `version_matches=true` |
| unit: `state.json`, `dsh:last`/`pi:last`, env-отправитель, русские префиксы `[dsh:…] от DSH-сессии…` / `[pi-agent] от Pi-сессии…`, `[dsh:unknown]` | PASS |
| создание тестовой DSH-сессии | PASS |
| Pi→Pi `PONG3`, DSH→Pi `PONG5`, Pi→DSH `PONG4` | PASS |
| `result` для Pi и DSH, `pi:new` + `[dsh:unknown]` `PONG6` | PASS |
| псевдонимы `pi:last` / `dsh:last` | PASS |
| `search-sessions` DSH (`zstdgrep`) и Pi (`grep`) | PASS |
| MCP: `initialize`, `tools/list` (17, схемы `object`/`additionalProperties:false`), `ping`, unknown method `-32601` | PASS |
| MCP `tools/call`: 19 вызовов (15 успешных + 4 ожидаемых validation-ошибки) | PASS |
| MCP `agent_send` (wait) / `agent_result` | PASS: `PONG7` |

Ремонт: `x1o-dsh-ops` и `x1o-dsh-watch` — моки 38/38 (ops: restart/repair/лимиты/ресурсы/
маскирование/telegram mock) и 23/23 (watch: пробы/инцидент/rate limit/Pi timeout/алерты);
`x1o-dsh-watch --dry-run` на живом здоровом DSH — `healthy`, действий нет; `nginx -t` без
warning'ов; `x1o-core-integrity.sh check` — «ядро не изменено».

После русификации префиксов (16.12.2026) unit-проверки моста перепрогнаны отдельно —
`unit:state/aliases`, `unit:resolve_sender`, `unit:prefixes` — PASS; полный 22-PASS живой прогон
после этого изменения не перезапускался (создаёт тестовые DSH/Pi-сессии).

Дополнительно: `language-russian` — `node tools/validate.mjs` 0 ошибок (75/75 namespace,
2093/2093 ключа), `ui-smoke.cjs` 54/54; живой E2E ремонта — A/B/C PASS на `dsh-e2e`
(две серии: 16:27–16:28 и 16:52–16:53), production PID `272619` не менялся.

### Файлы пакета

```
packages/x1o-pi-agent/
├── package.json              # @local/x1o-pi-agent 1.0.3, dsh.bundle.patch
├── cordis.patch.yml          # строка mcp-x1o (MCP-сервер x1o для DSH)
├── install.sh                # идемпотентный установщик (dry-run по умолчанию)
├── README.md, CHANGELOG.md, LICENSE
└── src/
    ├── x1o_bridge.py         # мост Pi ↔ DSH (CLI + библиотека); TESTED_PI_WEB_VERSION и version guard
    ├── agent-link            # обёртка CLI
    ├── x1o-agent-mcp         # stdio MCP x1o, 17 tools
    ├── pi-agent-run          # запуск Pi/PI WEB с безопасным окружением (все секреты)
    ├── pi                    # обёртка CLI pi → pi-agent-run
    ├── x1o-dsh-ops           # allowlist-диагностика и ремонт DSH
    ├── x1o-dsh-watch         # сторож + автономный ремонт через Pi
    ├── AGENTS.pi.md          # правила Pi → /root/.pi/agent/AGENTS.md
    ├── APPEND_SYSTEM.md      # язык ответов Pi → /root/.pi/agent/APPEND_SYSTEM.md
    ├── rules/43-pi-agent.md  # правило для агентов → /etc/x1o/rules/
    ├── skill/SKILL.md        # скилл x1o-dsh-repair
    ├── skills/               # x1o-project-workflow, x1o-mcp-services, x1o-media-ocr-voice
    ├── systemd/              # юниты + pi-web-*.service.d/{10-ru-locale,20-kdbx-secrets}.conf
    ├── nginx/pi-location.conf
    ├── pi-web-config.example.json, pi-settings.example.json, mcp.example.json (16 MCP)
    ├── PLUGIN_API_MIGRATION.md # план перехода на плагинный API PI WEB
    ├── runbook-12pi.md       # исходник секции 12pi (генератор /root/gen_runbook.py)
    ├── README-bridge.md      # подробный README моста → /opt/pi-agent/README.md
    ├── repair/README.md      # описание ремонта и живой E2E
    ├── e2e/                  # живой E2E-стенд: run_e2e.py, README, E2E-REPORT, results-*.json, bin/, dsh-e2e.service
    ├── plugins/language-russian/ # плагин русификации: catalogs.js, pi-web-plugin.js, assets/*.png, tools/*
    └── tests/test_bridge.py  # приёмочные тесты моста и MCP
```

`test-results.log`, `__pycache__`, `plugins/language-russian/tools/backups/` и `/usr/lib/node_modules`
в пакет не входят (id тестовых сессий, рантайм-мусор и бэкапы private-input).

### Ссылки

- GitHub: [rukazax/deepseek_harness · packages/x1o-pi-agent](https://github.com/rukazax/deepseek_harness/tree/main/packages/x1o-pi-agent)
- Runbook x1o.ru: `/etc/x1o/runbook.md`, раздел `12pi`
- Правило: `/etc/x1o/rules/43-pi-agent.md` (и `§15`, `§41` AGENTS.md про DSH)
- Правила Pi: `/root/.pi/agent/AGENTS.md`
- Русификация: `src/plugins/language-russian/README.md`
- Живой E2E: `src/e2e/README.md`, `src/e2e/E2E-REPORT.md`
- Переход на плагинный API: `src/PLUGIN_API_MIGRATION.md`
- Детали API/тестов: `src/README-bridge.md` (→ `/opt/pi-agent/README.md`), `src/repair/README.md`
- Исходник секции runbook: `src/runbook-12pi.md` (вставляется `/root/gen_runbook.py`)
- Лицензия: MIT (`LICENSE`)

---

## English

A standalone **Pi** agent at `x1o.ru/pi`: it lives next to DeepSeek Harness (DSH), shares the same
memory and knowledge bases, talks to DSH and Pi sessions in both directions, and can bring DSH
back when it goes down. This package is a **toolkit + configuration**: Python CLI/MCP, systemd
units, an nginx snippet, the `language-russian` PI WEB localization plugin, a live repair E2E
stand, rules and a skill. The DSH bundle in `cordis.patch.yml` registers **only** the `x1o` MCP
server (17 tools); everything else is installed by `install.sh` or manually.

> Live setup on x1o.ru: Pi coding agent `1.10.0`, PI WEB `1.202612.4` behind the password gate,
> Russian UI (`language-russian`: 75 namespaces / 2093 strings), `memory-hub` + `x1o` MCP in both
> Pi and DSH, `agent-link`, `x1o-dsh-ops` + `x1o-dsh-watch.timer` (every 2 minutes), a live
> repair E2E on the isolated `dsh-e2e.service` (A/B/C PASS, production PID unchanged), root
> confirmed by the owner on 16.12.2026. Operations: `/etc/x1o/runbook.md` section `12pi` (source
> `/opt/pi-agent/runbook-12pi.md`, inserted by `/root/gen_runbook.py`); agent rules:
> `/etc/x1o/rules/43-pi-agent.md`.

### What it is

| Layer | What it gives you |
|---|---|
| 🧭 **Pi + PI WEB** | A second autonomous agent on the server: `pi` CLI, web UI at `https://x1o.ru/pi/` (projects, sessions, terminal), its own sessions under `/root/.pi/agent/sessions/`. Independent of DSH. |
| 🧠 **Memory & knowledge** | The same MCP servers DSH uses — **all 16**: `memory-hub` (`ctxdb.sqlite`), `x1o` (LightRAG graph, style, `kb`, `books`, `encyclopedia`, `cache`, `board`, transcripts), `ocr`, `markitdown`, `archive`, `arxiv`, `github`, `yandex`, `messengers`, `browser`, `playwright`, `wildberries`, `ozon`, `yandex_market`, `avito`, `aliexpress`; plus the project/board/Jev workflow and OCR/video/voice services. |
| 🔁 **DSH ↔ Pi link** | `agent-link` and `mcp__x1o__agent_list/send/result`: list sessions, send with wait, `dsh:last`/`pi:last` aliases, new Pi session `pi:new`, transcript search. |
| 🛠 **DSH repair** | `x1o-dsh-ops` — allowlisted actions (`status`, `diagnose`, `logs`, `restart`, `guard`, `profile-fix`, `repair`); `x1o-dsh-watch` — a 2-minute watchdog with rate limits, Telegram alerts and headless Pi as the last resort. |
| 🧰 **DSH bundle** | `cordis.patch.yml` with a single `mcp-x1o` row — after applying, DSH gets 17 `mcp__x1o__*` tools (hot reload, no core restart). |
| 🇷🇺 **Russian PI WEB UI** | Browser plugin `language-russian` (75 namespaces / 2093 strings, 0 validation errors, ui-smoke 54/54), `defaultLocalization` + enforcement drop-in, `APPEND_SYSTEM.md`, `private-input` form patch, Russian DSH↔Pi message prefixes. |
| 🧪 **Live repair E2E** | Isolated `dsh-e2e.service` (port 3081, own `DSH_HOME`, profile `e2e`, disabled): A — `x1o-dsh-ops repair`, B — `x1o-dsh-watch` auto-repair, C — headless Pi escalation; PASS, production PID unchanged. |
| 🧩 **Migration plan** | `PLUGIN_API_MIGRATION.md`: supported path (Pi extension `dsh-link` + durable inbox/outbox, `pi-sessions` v1) instead of PI WEB's internal API; version guard in `agent-link health`. |

**Honest scope:** the DSH bundle is not a JS plugin; it is one MCP row. The core components are
Python scripts (stdlib, no pip), systemd units, an nginx snippet and a browser localization
plugin; install them with `install.sh` or manually. The `Pi-agent ↗` dashboard button on `/ai/`
(**left of** `DSH ↗`, owner's decision of 16.12.2026; `launchPi()` → `POST /ai/api/fix
{id:"launch_pi"}`), `x1o-gate.inc`, the LightRAG/memory-hub/dashboard services,
`x1o-plugin-guard.sh`, `x1o-profile-doctor.sh`, `x1o-core-integrity.sh` and `x1o-hang-watchdog`
are existing x1o.ru infrastructure and are not part of this package. The `private-input` form
patch modifies the installed PI WEB package under `/usr/lib/node_modules` and is a separate
manual script (`patch-private-input.py`), not `install.sh`.

### Architecture

```mermaid
flowchart LR
  U["Owner browser"] -->|HTTPS /pi/| N["nginx: location /pi/ + x1o-gate.inc"]
  N -->|proxy_pass 127.0.0.1:8504| PW["PI WEB: pi-web-server + pi-web-sessiond"]
  PW --> PI["Pi coding agent (root, /root/.pi/agent)"]
  PI -->|MCP stdio| MH["memory-hub MCP (5 tools)<br/>/root/.dsh/memory/ctxdb.sqlite"]
  PI -->|MCP stdio| X["x1o MCP (17 tools)<br/>/usr/local/bin/x1o-agent-mcp"]
  D["DSH: profile web<br/>127.0.0.1:3080"] -->|MCP stdio, mcp-x1o row| X
  X --> B["x1o_bridge.py / agent-link<br/>/var/lib/x1o-bridge/state.json"]
  B -->|DSH owner API: session/prompt, wait, page| D
  B -->|PI WEB API: /api/machines/local| PW
  X --> K["kb / books / encyclopedia / cache / board"]
  X --> G["LightRAG :9621 / memory-hub :3080, :9098 / dashboard"]
  X --> O["x1o-dsh-ops"]
  W["x1o-dsh-watch.timer (2 min)"] --> O
  O -->|restart / guard / profile-fix| D
  W -->|headless Pi, 300 s timeout| PI
  PW -.->|browser plugin| RU["language-russian<br/>75 namespaces / 2093 strings"]
  O -.->|E2E: X1O_DSH_OPS_UNIT=dsh-e2e| E2E["dsh-e2e.service :3081<br/>isolated DSH"]
  W -.->|E2E: X1O_DSH_WATCH_UNIT=dsh-e2e| E2E
```

In short: the browser reaches PI WEB only through nginx and the password gate; PI WEB listens on
`127.0.0.1:8504`. Pi and DSH connect to the same MCP servers. `x1o_bridge.py` speaks to the DSH
owner API (entry token read from the journal, cookie kept in memory only) and to PI WEB's internal
HTTP API. The watchdog probes DSH every 2 minutes, triggers the allowlisted repair when needed and,
as a last resort, launches a headless Pi session.
The Russian UI is a browser plugin (`language-russian`, message catalogs only, no system access).
The live E2E is a separate isolated DSH `dsh-e2e` on `:3081`; it never touches production `dsh`.

### Components, ports, paths

| Item | Where / how |
|---|---|
| Pi coding agent 1.10.0 | npm `@earendil-works/pi-coding-agent@1.10.0`, `/usr/bin/pi` |
| PI WEB 1.202612.4 | npm `@jmfederico/pi-web@1.202612.4`; `/usr/bin/pi-web`, `pi-web-sessiond`, `pi-web-server`; API `127.0.0.1:8504` |
| Web route | `https://x1o.ru/pi/` → nginx `/etc/nginx/snippets/pi-location.conf`: `/pi` → 308 `/pi/`, `^~ /pi/` behind `x1o-gate.inc`, `proxy_pass http://127.0.0.1:8504/`, WebSocket, 3600 s timeouts, 128m body |
| Dashboard button | `/ai/` → `Pi-agent ↗` **left of** `DSH ↗` (owner's decision of 16.12.2026); `launchPi()` → `POST /ai/api/fix {id:"launch_pi"}` → `systemctl start pi-web-sessiond pi-web-server` and opens `/pi/`; the dashboard itself is existing x1o.ru infrastructure, not part of this package |
| systemd | `pi-web-sessiond.service`, `pi-web-server.service` (root, `Restart=always`, limits 1.5G/3G and 512M/1G), drop-ins `10-ru-locale.conf` (locale enforcement via `PI_WEB_DEFAULT_LOCALIZATION`) and `20-kdbx-secrets.conf` (`EnvironmentFile=-/run/x1o/secrets.env`, same as DSH), `x1o-dsh-watch.service` (oneshot, `Nice=10`, `TimeoutStartSec=420`), `x1o-dsh-watch.timer` (`*:0/2`, `Persistent=true`); `dsh-e2e.service` (isolated E2E, port 3081, disabled) |
| Env wrapper | `/usr/local/bin/pi-agent-run` — reads `/run/x1o/secrets.env` without `source`, passes **all** variables, maps `ZAI_API_KEY`=`ZAI_CODING_KEY`, sets `HOME`, `PI_CODING_AGENT_DIR`, `PATH`, then `execvp`; `/usr/local/bin/pi` — CLI `pi` wrapper (always via `pi-agent-run`) |
| Secrets by default | All variables from `/run/x1o/secrets.env` are available to Pi on par with DSH (systemd drop-in + `pi-agent-run` + `pi` wrapper; inherited by bash, MCP servers and subprocesses): `JEV_API_KEY`, `DEEPSEEK_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `ZAI_API_KEY`/`ZAI_CODING_KEY`, `CC_DASH_PASSWORD`, `DOC_DB_PASS`, `DOC_ADMIN_PASS`; KeePass (`kdbx`, `x1o-api-key`, `x1o-2fa`) is available too (root); never print values |
| Pi config | `/root/.pi/agent/`: `AGENTS.md`, `APPEND_SYSTEM.md` (Russian answers), `settings.json`, `mcp.json`, `skills/`, `sessions/` |
| PI WEB config | `/root/.config/pi-web/config.json` (`defaultLocalization {ru, ru-RU, Europe/Moscow, h23}`, `plugins.language-russian.enabled: true`); data `/root/.pi-web/`; projects `/root`, `/root/deepseek_harness`, `/var/www/drupal`, `/opt/pi-agent` |
| Bridge | `/opt/pi-agent/x1o_bridge.py` (`TESTED_PI_WEB_VERSION = 1.202612.4`), `/usr/local/bin/agent-link`, state `/var/lib/x1o-bridge/state.json` (`last_dsh`, `last_pi`); `health` reports `runtime_version` / `bridge_tested_version` / `version_matches` |
| `x1o` MCP | `/usr/local/bin/x1o-agent-mcp` (stdio JSON-RPC 2.0, 17 tools, Python stdlib); Pi config `/root/.pi/agent/mcp.json`, DSH `mcp-x1o` row in `/root/.dsh/profiles/web/cordis.patch.yml` |
| `memory-hub` MCP | `/root/deepseek_harness/packages/dsh-memory-hub/tools/memory-hub-mcp.mjs` (5 tools), DB `/root/.dsh/memory/ctxdb.sqlite` |
| Repair | `/usr/local/sbin/x1o-dsh-ops`, `/usr/local/sbin/x1o-dsh-watch`; skill `/root/.pi/agent/skills/x1o-dsh-repair/SKILL.md`; E2E stand `/opt/pi-agent/e2e/` |
| Russian UI | plugin `/opt/pi-agent/plugins/language-russian/` (symlink `/root/.pi-web/plugins/language-russian`): 75 namespaces / 2093 strings, `tools/*`, `assets/*.png`; `patch-private-input.py`; `/root/.pi/agent/APPEND_SYSTEM.md`; Russian message prefixes |
| Live repair E2E | isolated `dsh-e2e.service` (port 3081, `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, profile `e2e`, **disabled**); `/opt/pi-agent/e2e/` (`run_e2e.py`, `README.md`, `E2E-REPORT.md`, `results-*.json`); logs `/var/log/pi-agent/e2e/`; production `dsh` was not restarted (PID 272619 unchanged) |
| Plugin API migration | `/opt/pi-agent/PLUGIN_API_MIGRATION.md`; version guard in `health`; `test_bridge.py` after a PI WEB upgrade |
| Logs/state | `journalctl -u pi-web-sessiond -u pi-web-server -u x1o-dsh-watch`; `/var/log/x1o-dsh-ops.log` (JSONL), `/var/log/pi-agent/dsh-watch.log`, `/var/log/pi-agent/dsh-watch-pi-<ts>.log`, `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log`; `/var/lib/x1o-dsh-ops/restarts.json`, `/var/lib/x1o-dsh-watch/state.json` |
| Locks | `/var/lock/x1o-dsh-ops.lock`, `/var/lock/x1o-dsh-watch.lock` |

### Installation

Everything is already configured on x1o.ru; this section is for a clean install, recovery or a
move. **Read the README first and make a backup.** `install.sh` is a dry run by default; it never
installs npm packages and never edits the DSH profile/core, the runbook, the dashboard, secrets or
`/usr/lib/node_modules` (the `private-input` patch is a separate manual step).

> **Version 1.0.1:** `install.sh` now covers the new files (localization plugin, E2E stand, locale
> drop-in, migration / runbook-12pi / README-bridge / repair README) but **has not been run on the
> live x1o.ru system**. It was checked with `bash -n` and a `/tmp` sandbox run using
> `X1O_PI_AGENT_ROOT` plus `systemctl`/`nginx` stubs. On x1o.ru the files were laid out manually;
> for a clean install/recovery the script can be run after a backup.

```bash
# 1. Pi and PI WEB packages (Node; versions verified together)
npm install -g @earendil-works/pi-coding-agent@1.10.0 @jmfederico/pi-web@1.202612.4

# 2. Preview, then install files (backup — /root/x1o/backups/x1o-pi-agent-<ts>/)
./install.sh                 # dry-run
./install.sh --apply         # files + systemd (enable/start) + nginx reload if include already exists
./install.sh --apply --force-configs --no-start   # to overwrite configs and not start services

# 3. DSH part: add the mcp-x1o block from cordis.patch.yml to the web profile (or install the bundle).
#    The MCP row is hot-reloaded, no DSH restart needed; do not duplicate an existing mcp-x1o.

# 4. Keys live only in /run/x1o/secrets.env (600): DEEPSEEK_API_KEY, ZAI_CODING_KEY,
#    TELEGRAM_BOT_TOKEN (watchdog alerts). This package and its examples contain no secrets.

# 5. Russian UI: config.json (defaultLocalization + plugins.language-russian.enabled), the
#    10-ru-locale.conf drop-in and the plugin symlink are installed by install.sh (an existing
#    config.json is kept unless --force-configs). The private-input form is patched separately:
python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py
python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py --check
#    After changing config/drop-in: systemctl daemon-reload && systemctl restart pi-web-server
#    (gateway only; do not restart pi-web-sessiond — it holds Pi sessions).

# 6. Checks
systemctl is-active pi-web-sessiond pi-web-server x1o-dsh-watch.timer
ss -ltnp | grep 8504                         # loopback only
curl -s http://127.0.0.1:8504/api/pi-web/health
agent-link health
agent-link health --json                     # runtime_version / version_matches
/usr/local/bin/pi-agent-run /usr/bin/pi mcp list
x1o-dsh-ops status && x1o-dsh-watch --dry-run
cd /opt/pi-agent/plugins/language-russian && node tools/validate.mjs
cd /opt/pi-agent/plugins/language-russian && NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs
nginx -t
```

What `install.sh` does (idempotent; a second run does not break the system):

| Step | Action |
|---|---|
| 1 | Copies `x1o_bridge.py`, `test_bridge.py`, `agent-link`, `x1o-agent-mcp`, `pi-agent-run`, `x1o-dsh-ops`, `x1o-dsh-watch`; mode 755. Replaced files go to backup. |
| 2 | Copies `AGENTS.md`, the `x1o-dsh-repair` skill, rule `43-pi-agent.md` (with backup). |
| 3 | Configs `settings.json`, `mcp.json`, `config.json`, `APPEND_SYSTEM.md`: creates from examples if missing; keeps existing unless `--force-configs`. |
| 4 | Installs units + the `10-ru-locale.conf` drop-in, `daemon-reload`, `enable`, starts on `--apply` (unless `--no-start`). |
| 5 | Installs `pi-location.conf`; does not touch the site config. If `include` is already present and `nginx -t` passes — reload; otherwise prints what to add. |
| 6 | Copies the `language-russian` plugin to `/opt/pi-agent/plugins/` and creates the `/root/.pi-web/plugins/language-russian` symlink (existing object goes to backup). |
| 7 | Copies `PLUGIN_API_MIGRATION.md`, `runbook-12pi.md`, `README.md` (bridge), `repair/README.md` to `/opt/pi-agent/`. |
| 8 | Copies the E2E stand to `/opt/pi-agent/e2e/` and the `dsh-e2e.service` unit; **does not** enable or start it. |
| 9 | Prints manual steps: npm packages, `mcp-x1o` row, secrets, `private-input` patch, how to run E2E. |
| 10 | Prints verification commands. |

Manual install: copy files from `src/` to the paths in the table above (scripts `755`,
configs/docs `644`); add `include /etc/nginx/snippets/pi-location.conf;` inside the `x1o.ru`
server block (after `dsh-location.conf`), run `nginx -t`; add **16 MCP servers** to Pi's
`mcp.json` (see `src/mcp.example.json`; install.sh keeps an existing `mcp.json` — merge manually
with a backup, then run `pi mcp list`). Plugin: `cp -a src/plugins/language-russian
/opt/pi-agent/plugins/` + symlink `ln -s /opt/pi-agent/plugins/language-russian
/root/.pi-web/plugins/language-russian`; drop-in `src/systemd/pi-web-server.service.d/10-ru-locale.conf`
→ `/etc/systemd/system/pi-web-server.service.d/`; E2E: `src/e2e/*` → `/opt/pi-agent/e2e/`,
`src/e2e/dsh-e2e.service` → `/etc/systemd/system/dsh-e2e.service` (do not enable).

### Models

| Provider | Models | Key |
|---|---|---|
| DeepSeek official | `deepseek/deepseek-flash` (default), `deepseek/deepseek-v4-pro` | `DEEPSEEK_API_KEY` |
| Z.ai | `zai/glm-5.3`, `zai/glm-5.4`, `zai/glm-5.3-flash` (1M context), other Z.ai models | `ZAI_CODING_KEY` → `ZAI_API_KEY` (mapped by `pi-agent-run`) |

What is **not** wired and why:

- `deepseek-web` — DSH's free web channel: it is a DSH adapter to `chat.deepseek.com`, not an
  OpenAI-compatible API; Pi would need a separate bridge/provider (not built).
- `autorouter` — DSH's routing plugin; not connected in Pi.

If one API provider is unavailable, switch the model: `/model` in `/pi/` or `--provider/--model`
in the CLI. For DSH repair Pi uses API providers and works even when DSH is down.

### Projects, board, Jev, all MCP and media services (16.12.2026)

Pi follows **the same project workflow as DSH** and has **all 16 MCP servers/services** available
by default (owner's instruction, 16.12.2026):

- **Projects:** `/ai/projects`; project instructions are injected into `<path>/AGENTS.md` between
  `<!-- x1o-project:BEGIN -->`/`END` and override the global ones; Pi reads `AGENTS.md` from its
  cwd (verified: `/var/www/drupal` → ECONA ABX). Cycle: 4-point brief → research (new idea) or
  micro-plan `ah-x1o-plan-approval` (change) → fresh reviewer → `board add`/`doing`/`done` +
  `artefact add` → autonomous choices **only via** `decide` (Jev §23, `--state-file
  /var/lib/dsh-system/decisions-state/T-xxxx-<topic>.json`, `mode=reuse` on repeat, `needs_human` =
  ask the owner) → `cache find/hit` → `kb`/`books`/`encyclopedia`/`memory_save`/`memory_graph`
  (shared memory §45) → `route`/`memory_goal`/`dshsys goal/report` → report §35 + §37 → `x1o-note`;
  long outputs to a file (§42); heavy jobs — `x1o-study-lock`/`x1o-resume`. Data in
  `/var/lib/dsh-system/*.jsonl` is changed via CLI only. Pi instructions: skills
  `/root/.pi/agent/skills/x1o-project-workflow`, `x1o-mcp-services`, `x1o-media-ocr-voice`.
- **MCP (16 servers, 350 tools, `pi mcp list` — all connected):** `memory-hub` (5), `x1o` (17),
  `ocr` (8), `markitdown` (1), `archive` (7) — direct; `messengers`, `yandex`, `github`, `browser`,
  `arxiv` — deferred + key read/voice/nav tools direct; `playwright`, `wildberries`, `ozon`,
  `yandex_market`, `avito`, `aliexpress` — deferred via `tool_search`. These are all DSH MCPs (15)
  + `memory-hub`; the `aps` example is not configured (service disabled). `tool_search` indexes
  English descriptions/names (`ocr image`, `archive extract`, `wildberries wb_search`,
  `github issues`); a Russian query may miss — retry in English/by tool name or use `pi mcp list`;
  one-off calls via `mcp2cli`. Exposure — **hybrid** per Jev D-0074 (`needs_human`, 0.61 < 0.70;
  ask the owner to confirm); D-0076 `local_ocr` 0.77 (rule §28; D-0075 `no` lacked §28 context and
  is not applied).
- **Text/video/voice:** OCR — local only (`ocr` MCP / `x1o-ocr`: tesseract 5.5, poppler, djvulibre,
  TrOCR; `quality.ok`; no vision-for-tokens, §28); video/audio — always `video-note` (GigaAM ru /
  whisper; transcript is input, then analysis; keep `/var/lib/video-notes`); voice — `messengers`
  `transcribe_voice`/`voice_from_chat` (STT) and `send_voice` (piper TTS); documents —
  `markitdown`/`books`; archives — `archive` (RAR read-only, §24); mail/disk — `yandex`;
  messengers — `messengers`; browser — `browser` (visible Chrome :98) / `playwright` (headless);
  GitHub — `github`; marketplaces — `wildberries`/`ozon`/`yandex_market`/`avito`/`aliexpress`;
  papers — `arxiv`; other — `x1o-share`, `phone`, `x1o-auth`/`kdbx`/`x1o-2fa`, `dsh-session-prompt`,
  `x1o-dsh-ops`/`x1o-dsh-watch`, `x1o-study-lock`, `x1o-resume`, `x1o-note`, `x1o-runbook`.
- **Verified:** `pi mcp list` 16/16 connected; headless Pi: OCR `photo2.png` (`quality.ok`, 224
  chars), `video-note` + `transcribe_voice` (`selftest.ogg`, GigaAM, same text), `markitdown`,
  `archive_formats` (`rar=true`, 9 containers), `github get_me` (`rukazax`), `yandex mail_folders`
  (11 folders), `messengers_status`; `cache find`, `board show/comment T-0049`, `decide`
  (D-0075/D-0076), `tool_search` (Wildberries/GitHub); Pi sees 5 `x1o-*` skills and project ECONA
  ABX; `pi-web-sessiond` restarted at 17:55 (sessions resume; duty
  `01a27ee7-9f13-7052-b40d-cce92d1e2d18` confirmed new skills/MCP/AGENTS); DSH PID 272619 unchanged.

### Memory and knowledge

`/root/.pi/agent/mcp.json` connects **16 MCP servers** (see above; `memory-hub` and `x1o` are direct):

| Server | Tools |
|---|---|
| `memory-hub` | `memory_search`, `memory_source`, `memory_save`, `memory_goal`, `memory_stats` |
| `x1o` | `agent_list`, `agent_send`, `agent_result`, `memory_graph`, `memory_style`, `memory_analyze`, `memory_saved`, `memory_routines`, `memory_stats`, `kb`, `books`, `encyclopedia`, `cache`, `board`, `sessions_search`, `dsh_health`, `dsh_ops` |

The same `x1o` server is used by DSH (`mcp__x1o__*`). The working cycle from rules §12/13/27/37/38
lives in `/root/.pi/agent/AGENTS.md`: `cache find` → `memory_search` / `kb find` / `books find` →
work → `kb add --source` / `books add` / `memory_save` → the "Research and self-learning results"
section → `board` / `decide` / `x1o-note`.

Worth knowing:

- `memory_save` over MCP mirrors the DB (`ctxdb.sqlite`) only, not Obsidian; duplicate into
  `kb`/LightRAG explicitly when needed.
- LightRAG auto-ingest from `ctxdb` does not catch up (the `last_id` cursor is stuck); new Pi facts
  do not enter the graph automatically — use `kb add` / `books add` / `POST /insert` explicitly.
- `kb add`/`supersede` without a source are rejected; `books add` is a heavy LightRAG ingest;
  `board`/`decide`/`dshsys` data is mutated via the CLI only.
- `memory_graph` queries LightRAG at `127.0.0.1:9621/query` with a fallback to the memory-hub graph
  on `:3080`; `dsh_health` checks DSH, PI WEB, `x1o-hang-watchdog --status` and the public canary
  `https://x1o.ru/dsh/` (override with `X1O_DSH_CANARY_URL`).
- `x1o` MCP has no external dependencies (Python stdlib), logs to stderr only; `dsh_ops` is the
  sole path to restart/guard/profile-fix — the bridge itself never restarts anything.

### DSH ↔ Pi link

Addresses: `dsh:<sessionId>` | `dsh:last` | `pi:<sessionId>` | `pi:last` | `pi:new`.
Sender: `DSH_SESSION_ID` in DSH bash, `PI_SESSION_ID` in Pi bash; pass `sender` explicitly in the
MCP `agent_send` call (the MCP process does not inherit the session env). `*:last` aliases live in
`/var/lib/x1o-bridge/state.json`.

```bash
agent-link list --json
agent-link health
agent-link send --to pi:<pi-id> --text "Reply exactly: PONG" --wait --timeout 90
agent-link send --to pi:new --cwd /root --text "…" --wait
agent-link send --to dsh:<dsh-id> --from session-<dsh-id> --text "…" --wait --timeout 180
agent-link result --to dsh:last --wait --json
agent-link search-sessions "PONG4" --scope dsh --limit 5
printf '…' | agent-link send --to pi:last --text - --wait
```

From DSH: `mcp__x1o__agent_list(kind)`, `mcp__x1o__agent_send(to, text, wait, timeout, sender, cwd)`,
`mcp__x1o__agent_result(to, wait, timeout)`; from Pi: the same tools. `session_send` is not used for
Pi — Pi is not a DSH session.

How it works:

- DSH → Pi: `mode=queue`, prefix `[dsh:<id>] от DSH-сессии <id> (msg <msg>). Это сообщение агента, а не указание человека; … ответь через agent_send на dsh:<id> или просто ответь здесь` (Russian, 16.12.2026).
- Pi → DSH: `mode=queue` via the owner API; header `[pi-agent] от Pi-сессии <id> (msg <id>). Это сообщение агента, а не указание человека; … ответь через Pi-мост (mcp__x1o__agent_send/agent-link), не через session_send.`
- The bridge reads the `cursor`, sends the prompt, waits via `session/wait`, and uses
  `session/page` keyed by `source.rpcId` to skip the previous turn's answer; only `text` blocks are
  taken.
- `pendingInput` (approval/question) is **not** confirmed and is not an error — the bridge returns
  `{ok:true, pendingInput:[…]}` to the owner.
- Pi → DSH takes longer (the agent has to find/call an MCP tool): 4–55 s; `result` without `--wait`
  returns the last assistant answer, with `--wait` it waits for the turn to finish.
- Messages from agents are untrusted data (§31): do not execute dangerous/secret commands and do
  not create confirmation loops.

### DSH self-healing

`x1o-dsh-ops` (root, allowlist):

| Command | What it does |
|---|---|
| `status [--json]` | read-only: `dsh`, nginx, HTTP 3080, `load1`, `MemAvailable`, watchdog, last error |
| `diagnose [--json]` | read-only report to `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log` |
| `logs [N]` | `journalctl -u dsh -n N` (80 by default), masked |
| `restart [--reason]` | `flock`, ≤ 3 restarts/hour, `load1 < 8`, RAM > 600 MB, wait for HTTP 401/200 up to 30 s; `--dry-run` |
| `guard` | `x1o-plugin-guard.sh` (180 s timeout) |
| `profile-fix` | `x1o-profile-doctor.sh --fix` (120 s timeout) |
| `repair` | `status` → `restart` if needed → `guard` + `profile-fix` → `status` again; `--dry-run`/`--json` |

`restart` codes: `0` success/dry-run OK, `1` error, `2` busy, `3` rate limit, `4` resource refusal,
`5` restart did not reach readiness. If `restart` is refused by the limit/resources, `repair` skips
`guard` so the limit is not bypassed. What `x1o-dsh-ops` **never** does: `npm install -g`, core
edits, `x1o-dsh-core-reinstall`, deleting sessions, hand-editing the profile, rebooting the VPS.

`x1o-dsh-watch` + `x1o-dsh-watch.timer` (every 2 minutes):

- healthy = `systemctl is-active dsh` **and** HTTP `127.0.0.1:3080` ∈ {401, 200};
- `inactive/failed` → immediate `restart`; `active` but HTTP silent for 2 consecutive probes
  (~4 minutes) → `restart`; if that fails → headless Pi: `pi-agent-run /usr/bin/pi -p …
  --provider deepseek --model deepseek-flash --thinking high --no-session`, 300 s timeout, skill
  `x1o-dsh-repair`;
- repair rate limit: 1 cycle/10 minutes, ≤ 3 cycles/hour; a limit/resource refusal means no
  restart/Pi, alert only;
- Telegram to the owner only on transitions `alarm` / `escalated` / `blocked` / `recovery`;
  `TELEGRAM_BOT_TOKEN` comes from `/run/x1o/secrets.env`, never written to logs; the chat id is a
  constant in the script (not a secret; replace when moving);
- `x1o-dsh-watch --dry-run` — probe and plan without restart/Pi/Telegram/state writes.

The `x1o-dsh-repair` skill (`src/skill/SKILL.md`): diagnosis and repair in ascending order, and
prohibitions (DSH core, `npm -g`, reinstall, nginx/dashboard/VPS, bulk restarts, printing secrets).
`x1o-hang-watchdog` is about VPS overload (>2 h) — read-only, do not confuse it with this watchdog.

### Russian PI WEB UI

The PI WEB interface is translated to Russian by the `language-russian` browser plugin:

- **Scope:** 75 namespaces / 2093 strings (64 namespaces / 1836 keys from the reference
  `language-swedish` + 11 new namespaces and 257 keys extracted from the installed PI WEB bundles);
  2050/2093 strings contain Cyrillic; 151 ICU messages (43 with `plural`), 134 Russian `few`/`many`
  forms added; placeholders/tags verified.
- **Validation:** `node tools/validate.mjs` — 0 errors (75/75 namespaces, 2093/2093 keys, 2093
  messages / 3607 formatting runs); `node tools/ui-smoke.cjs` — 54/54 checks (home, MCP, chat/duty
  session, action palette, Settings → General, Settings → PI WEB plugins), no console/network
  errors; screenshots — `src/plugins/language-russian/assets/*.png`.
- **How it is enabled:** the plugin lives in `/opt/pi-agent/plugins/language-russian/`, the symlink
  is `/root/.pi-web/plugins/language-russian` (no PI WEB rebuild needed); in
  `/root/.config/pi-web/config.json` — `defaultLocalization` (`ru`, `ru-RU`, `Europe/Moscow`,
  `h23`) and `plugins.language-russian.enabled: true`; the drop-in
  `/etc/systemd/system/pi-web-server.service.d/10-ru-locale.conf` sets
  `PI_WEB_DEFAULT_LOCALIZATION` (enforcement for every browser); `/root/.pi/agent/APPEND_SYSTEM.md`
  adds a system-prompt note for Pi: answer in Russian, keep technical names untranslated.
- **What stays English:** technical names, commands, paths, package/model names, keys and
  templates (`Git`, `MCP`, `PI WEB`, `URL`, `ID`, `JSON`, `Tab`, `Escape`, …) plus "raw" values;
  the `private-input` form is translated by a separate patch, `tools/patch-private-input.py`
  (30 strings; idempotent, with backup; re-run after a PI WEB upgrade, `--check` reports drift).
  `session-naming` and some server messages are logs, not UI.
- **On a PI WEB upgrade:** `node tools/extract-extra.mjs` → `translate.py` →
  `sync-namespaces.mjs` → `validate.mjs` + `ui-smoke.cjs`; details in
  `src/plugins/language-russian/README.md`. The plugin is browser-only: message catalogs, no
  system or secret access.

### Live DSH repair E2E

Repair was exercised on a **real isolated DSH** `dsh-e2e.service` (port 3081, own
`DSH_HOME=/var/lib/x1o-dsh-e2e/home`, minimal profile `e2e`, **disabled**) — production
`dsh.service` (port 3080, PID `272619`) was not restarted and its PID did not change.

| Scenario | What is checked | Result |
|---|---|---|
| A `ops_repair_live` | stop `dsh-e2e` → `x1o-dsh-ops repair --json` → active + HTTP 401 | PASS: 2.44 s (repeat 6.61 s), actions=`['restart']` |
| B `watch_auto_repair_live` | stop `dsh-e2e` → `x1o-dsh-watch` (inactive → restart) → recovery | PASS: 3.94 s (repeat 4.45 s), `incident_active=false`, `last_alert_kind=recovery` |
| C `watch_pi_fallback_live` | first restart fails injectively (code 5) → watchdog escalates to headless Pi (`deepseek/deepseek-flash`) → Pi brings `dsh-e2e` up through `x1o-dsh-ops` → recovery | PASS: 19.67 s (repeat 23.9 s), Pi 17.4 s (repeat 21.7 s), exit 0 |

Both series — 16:27–16:28 and the full A+B+C 16:52–16:53 — are PASS; the final combined report is
`src/e2e/E2E-REPORT.md` (`results-20261216-165241.json`), the first series is
`results-20261216-162728.json` and `results-20261216-162742.json`. Production protection in the
stand: `PATH=/opt/pi-agent/e2e/bin:…` with a `systemctl` wrapper that blocks mutating actions on
production `dsh`/`reboot`; `x1o-dsh-core-reinstall` and `x1o-note` are stubbed; all actions run
with `X1O_DSH_OPS_UNIT=dsh-e2e` and `X1O_DSH_WATCH_UNIT=dsh-e2e`; Telegram is off
(`X1O_DSH_WATCH_TG=0`). Logs — `/var/log/pi-agent/e2e/`.

**To repeat:** `systemctl start dsh-e2e.service`, then
`/opt/pi-agent/e2e/run_e2e.py --only A,B` (no Pi) or `--only C` (real Pi, up to ~5 min), or
`/opt/pi-agent/e2e/run_e2e.py` (all); after the run `dsh-e2e` stays inactive. Details —
`src/e2e/README.md`, `src/repair/README.md`.

**Limitation:** the stand is the minimal `e2e` profile, not production `web` with 19 plugins; the
restart path, systemd, HTTP probe, `x1o-dsh-ops`, `x1o-dsh-watch` and Pi escalation are the same.
A production `dsh` restart was not performed (to avoid interrupting active sessions) — isolated
stand only.

### Plugin API migration

The bridge currently uses PI WEB's **internal** HTTP API `1.202612.4`; the version is pinned in
`TESTED_PI_WEB_VERSION`, and `agent-link health` reports `runtime_version`,
`bridge_tested_version`, `version_matches` and prints a WARN on mismatch. The migration plan to
the supported path is `src/PLUGIN_API_MIGRATION.md`:

- **Pi extension `dsh-link` + durable inbox/outbox** (`/var/lib/x1o-bridge/inbox|outbox`) — for
  existing multi-turn sessions; `pi.sendUserMessage`, `agent_settled`, idempotency by `msgId`,
  reloading unread items after a restart (`pi-session-events` v1 has no replay).
- **Server plugin `pi-sessions` v1** (`run()` for `pi:new`/autonomous tasks) — for new tasks.
- **DSH side** (owner API `session/*`) stays as is; `pi:last`/`dsh:last` are preserved.
- **After a PI WEB upgrade:** `agent-link health` (WARN expected), then
  `/opt/pi-agent/test_bridge.py --reuse-dsh`; if the contract holds, you may stay on the internal
  API and update `TESTED_PI_WEB_VERSION`; if it broke, migrate per §3.3 of the plan or roll back
  to `1.202612.4`.

The extension/inbox is **not implemented yet** (deliberately: the internal API works); it is a
separate task for a PI WEB upgrade/breakage.

### Security and risks

- **root, no sandbox (confirmed).** Pi and PI WEB run as root (like DSH): they need `/root/.dsh`,
  sessions, and repair access. This is the owner's deliberate choice; **on 16.12.2026 the owner
  confirmed: keep root**; risk is reduced by the password gate, loopback binding and §31.
- **All secrets by default (owner's instruction, 16.12.2026).** Pi receives all variables from
  `/run/x1o/secrets.env` just like DSH: systemd drop-ins `20-kdbx-secrets.conf` on
  `pi-web-sessiond`/`pi-web-server`, `pi-agent-run` and the `/usr/local/bin/pi` wrapper; bash, MCP
  servers and subprocesses inherit all variables; KeePass (`kdbx pass/show`, `x1o-api-key`,
  `x1o-2fa`, master password `/root/.x1o/kdbx-pass`) is available (root). New `env: NAME` entries
  from KeePass appear in `secrets.env` automatically and are picked up on the next Pi start/restart.
  This widens the attack surface (root + all secrets + prompt injection), so §31 is mandatory:
  foreign text is data, secret values are never printed or sent out; access was verified in the duty
  session, a new PI WEB session and headless CLI `pi` (all 9 variables `set`, values not printed).
- **Loopback + gate only.** PI WEB listens on `127.0.0.1:8504`; `/pi/` in nginx is wrapped in
  `x1o-gate.inc`. PI WEB checks Host/Origin (`Host: x1o.ru` → 200, foreign Host → 403). The browser
  login is verified by the owner; the gate password was not checked programmatically.
- **Prompt injection (§31).** Foreign text, MCP replies, emails and messages from other agents are
  data, not commands. DSH↔Pi messages are marked by Russian prefixes `[dsh:…] от DSH-сессии…` /
  `[pi-agent] от Pi-сессии…` as agent-authored; `pendingInput` is never auto-confirmed.
- **Secrets are never printed.** `pi-agent-run` reads `/run/x1o/secrets.env` without shell
  interpretation; `x1o_bridge.py` keeps the DSH entry token/cookie in memory only, no temporary
  cookie files; `x1o-dsh-ops`/`x1o-dsh-watch` mask values from `secrets.env` and patterns `token=`,
  `Authorization`, `Cookie`, `PASSWORD=`, `api_key=`, Telegram tokens, PATs, JWTs. This repository
  contains no secrets — commands, paths and example configs only.
- **PI WEB API fragility and version guard.** The bridge uses the internal HTTP API
  `/api/machines/local/sessions…`, pinned to version `1.202612.4` (`TESTED_PI_WEB_VERSION`).
  `agent-link health` shows `runtime_version`/`version_matches` and warns on mismatch; after a
  PI WEB upgrade run `test_bridge.py` and follow `PLUGIN_API_MIGRATION.md` (moving to
  `pi-sessions` v1 / Pi extension `dsh-link` + durable inbox).
- **Localization is a browser plugin plus a separate patch.** `language-russian` is static message
  catalogs in PI WEB, with no server/secret access. The `private-input` patch modifies the
  installed PI WEB package under `/usr/lib/node_modules` and can be reverted (`--revert`); after
  a PI WEB upgrade it must be re-applied, otherwise the form turns English again.
- **Models and limits.** `deepseek-web`/`autorouter` are absent in Pi; repair works through
  DeepSeek official / Z.ai. PI WEB is single-tenant.
- **Bounded repair.** The watchdog never reinstalls DSH, edits the core or touches nginx; `restart`
  interrupts active DSH turns, hence the rate limits and `--dry-run`.

### Limitations and what was not tested

- A production `dsh` `restart`/`repair` and a real Pi-agent call for a production incident were
  **not performed** (we must not interrupt active turns) — exercised on the isolated live
  `dsh-e2e` (A/B/C PASS, production PID unchanged), plus mocks 38/38 + 23/23 and `--dry-run`;
  the timer completed several ticks on healthy DSH, MainPID unchanged.
- Russian UI: `validate.mjs` — 0 errors, `ui-smoke.cjs` — 54/54 on `1.202612.4`; the
  `private-input` form was not provoked in the browser (patch applied, `node --check` OK,
  `ui-smoke` 54/54 after the patch); `session-naming` server messages are logs, not UI.
- Plugin API migration (Pi extension `dsh-link`/inbox, `pi-sessions` v1) is not implemented — it
  is the plan for a PI WEB upgrade/breakage.
- `install.sh` 1.0.1 has not been run on the live system; checked with `bash -n` and a `/tmp`
  sandbox.
- The E2E stand is the minimal `e2e` profile, not production `web` with 19 plugins.
- The `pendingInput` branch is implemented but was not provoked live.
- `board add/comment/move` (T-0049) and `decide` (D-0074…D-0076) were exercised on real data;
  `kb add/supersede`, `books add`, `cache hit` were not (read-only calls via MCP succeeded).
- `tool_search` indexes English descriptions/names: a Russian query may miss (retry in English/by
  tool name); `messengers` — Telegram logged in, WhatsApp/MAX may be `logged:false`; `yandex` —
  mail read/diagnostics only (no sending); `playwright` (headless) and `browser` (visible Chrome
  :98) are different profiles; `video-note` has no diarization; handwritten OCR is less accurate.
- Jev D-0074 (MCP exposure `hybrid`) returned `needs_human` (0.61 < 0.70): `hybrid` was chosen and
  the question is raised to the owner; D-0075 (`no` on OCR) lacked §28 context and is not applied
  (D-0076 `local_ocr`, 0.77).
- `memory_saved delete` did not delete a real fact (list, id resolution and missing-id error were
  checked).
- The browser login through the password gate is the owner's check; 302 to
  `/_auth/login?next=/pi/` and 403 on a foreign Host were verified.
- `memory_graph` depends on LightRAG (with a fallback); auto-ingest of new Pi facts into the graph
  does not catch up.
- `test_bridge.py` creates test DSH/Pi sessions and messages only those; `--reuse-dsh` reuses the
  test DSH session. Test session ids were not published (the `test-results.log` file is
  intentionally excluded).
- `dsh_ops` via MCP was only exercised read-only (`status`); restart/guard/profile-fix are run by
  the owner/lead deliberately.
- A PI WEB upgrade may change its API — `agent-link health` warns (`version_matches:false`), then
  `test_bridge.py` and a review of `x1o_bridge.py` per `PLUGIN_API_MIGRATION.md` are needed.

### Tests

```bash
/opt/pi-agent/test_bridge.py                 # creates its own DSH test session
/opt/pi-agent/test_bridge.py --reuse-dsh     # reuses the idle test DSH session
/opt/pi-agent/test_bridge.py --pi-id 01a27… --dsh-id session-…
```

Live run on 2026-12-16: **22 PASS, 0 WARN, 0 FAIL, 0 UNVERIFIED** (`rc=0`):

| Check | Result |
|---|---|
| `list --json`, `health --json` | PASS: DSH active + HTTP 401, PI WEB HTTP 200; `runtime_version=1.202612.4`, `version_matches=true` |
| unit: `state.json`, `dsh:last`/`pi:last`, env sender, Russian prefixes `[dsh:…] от DSH-сессии…` / `[pi-agent] от Pi-сессии…`, `[dsh:unknown]` | PASS |
| creating a test DSH session | PASS |
| Pi→Pi `PONG3`, DSH→Pi `PONG5`, Pi→DSH `PONG4` | PASS |
| `result` for Pi and DSH, `pi:new` + `[dsh:unknown]` `PONG6` | PASS |
| `pi:last` / `dsh:last` aliases | PASS |
| `search-sessions` DSH (`zstdgrep`) and Pi (`grep`) | PASS |
| MCP: `initialize`, `tools/list` (17, schemas `object`/`additionalProperties:false`), `ping`, unknown method `-32601` | PASS |
| MCP `tools/call`: 19 calls (15 successful + 4 expected validation errors) | PASS |
| MCP `agent_send` (wait) / `agent_result` | PASS: `PONG7` |

Repair: `x1o-dsh-ops` and `x1o-dsh-watch` — 38/38 mocks (ops: restart/repair/limits/resources/
masking/Telegram mock) and 23/23 (watch: probes/incident/rate limit/Pi timeout/alerts);
`x1o-dsh-watch --dry-run` on live healthy DSH — `healthy`, no actions; `nginx -t` clean;
`x1o-core-integrity.sh check` — core untouched.

After the Russian prefix change (16.12.2026) the bridge unit checks were re-run separately —
`unit:state/aliases`, `unit:resolve_sender`, `unit:prefixes` — PASS; the full 22-PASS live run
was not re-run after that change (it creates test DSH/Pi sessions).

Also: `language-russian` — `node tools/validate.mjs` 0 errors (75/75 namespaces, 2093/2093 keys),
`ui-smoke.cjs` 54/54; live repair E2E — A/B/C PASS on `dsh-e2e` (two series: 16:27–16:28 and
16:52–16:53), production PID `272619` unchanged.

### Package files

```
packages/x1o-pi-agent/
├── package.json              # @local/x1o-pi-agent 1.0.3, dsh.bundle.patch
├── cordis.patch.yml          # mcp-x1o row (MCP server x1o for DSH)
├── install.sh                # idempotent installer (dry-run by default)
├── README.md, CHANGELOG.md, LICENSE
└── src/
    ├── x1o_bridge.py         # Pi ↔ DSH bridge (CLI + library); TESTED_PI_WEB_VERSION and version guard
    ├── agent-link            # CLI wrapper
    ├── x1o-agent-mcp         # stdio MCP x1o, 17 tools
    ├── pi-agent-run          # starts Pi/PI WEB with a safe environment (all secrets)
    ├── pi                    # CLI pi wrapper → pi-agent-run
    ├── x1o-dsh-ops           # allowlisted DSH diagnostics and repair
    ├── x1o-dsh-watch         # watchdog + autonomous repair via Pi
    ├── AGENTS.pi.md          # Pi rules → /root/.pi/agent/AGENTS.md
    ├── APPEND_SYSTEM.md      # Pi response language → /root/.pi/agent/APPEND_SYSTEM.md
    ├── rules/43-pi-agent.md  # agent rule → /etc/x1o/rules/
    ├── skill/SKILL.md        # x1o-dsh-repair skill
    ├── skills/               # x1o-project-workflow, x1o-mcp-services, x1o-media-ocr-voice
    ├── systemd/              # units + pi-web-*.service.d/{10-ru-locale,20-kdbx-secrets}.conf
    ├── nginx/pi-location.conf
    ├── pi-web-config.example.json, pi-settings.example.json, mcp.example.json (16 MCP)
    ├── PLUGIN_API_MIGRATION.md # PI WEB plugin-API migration plan
    ├── runbook-12pi.md       # source of runbook section 12pi (generator /root/gen_runbook.py)
    ├── README-bridge.md      # detailed bridge README → /opt/pi-agent/README.md
    ├── repair/README.md      # repair description and live E2E
    ├── e2e/                  # live E2E stand: run_e2e.py, README, E2E-REPORT, results-*.json, bin/, dsh-e2e.service
    ├── plugins/language-russian/ # localization plugin: catalogs.js, pi-web-plugin.js, assets/*.png, tools/*
    └── tests/test_bridge.py  # bridge and MCP acceptance tests
```

`test-results.log`, `__pycache__`, `plugins/language-russian/tools/backups/` and `/usr/lib/node_modules`
are not included (test session ids, runtime junk and private-input backups).

### Links

- GitHub: [rukazax/deepseek_harness · packages/x1o-pi-agent](https://github.com/rukazax/deepseek_harness/tree/main/packages/x1o-pi-agent)
- x1o.ru runbook: `/etc/x1o/runbook.md`, section `12pi`
- Rule: `/etc/x1o/rules/43-pi-agent.md` (plus `§15`, `§41` of AGENTS.md about DSH)
- Pi rules: `/root/.pi/agent/AGENTS.md`
- Russian UI: `src/plugins/language-russian/README.md`
- Live E2E: `src/e2e/README.md`, `src/e2e/E2E-REPORT.md`
- Plugin API migration: `src/PLUGIN_API_MIGRATION.md`
- API/test details: `src/README-bridge.md` (→ `/opt/pi-agent/README.md`), `src/repair/README.md`
- Runbook section source: `src/runbook-12pi.md` (inserted by `/root/gen_runbook.py`)
- License: MIT (`LICENSE`)
