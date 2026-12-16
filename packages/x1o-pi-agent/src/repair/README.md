# Контур автономной диагностики и безопасного ремонта DSH (x1o.ru)

Дата: 16.12.2026. Исполнитель: `impl-repair` (постановка lead). Статус: **создано и проверено
в dry-run/моках; таймер НЕ включён** — включение/старт делает lead после проверки.

## Что это

Быстрый сторож именно DSH (не путать с `x1o-hang-watchdog`, который про перегрузку VPS >2 ч).
Два скрипта, systemd-таймер, Pi-skill и этот README. Никаких перезагрузок VPS, никаких
`npm -g`, никаких правок ядра DSH и nginx.

| Компонент | Путь |
|---|---|
| allowlist-хелпер | `/usr/local/sbin/x1o-dsh-ops` (root:root, 755, Python 3 stdlib) |
| сторож | `/usr/local/sbin/x1o-dsh-watch` (root:root, 755, Python 3 stdlib) |
| юнит | `/etc/systemd/system/x1o-dsh-watch.service` (oneshot, Nice=10, TimeoutStartSec=420) |
| таймер | `/etc/systemd/system/x1o-dsh-watch.timer` (`OnCalendar=*:0/2`, `Persistent=true`, `RandomizedDelaySec=10`) |
| Pi-skill | `/root/.pi/agent/skills/x1o-dsh-repair/SKILL.md` |
| состояние сторожа | `/var/lib/x1o-dsh-watch/state.json` |
| состояние рестартов | `/var/lib/x1o-dsh-ops/restarts.json` |
| лог сторожа | `/var/log/pi-agent/dsh-watch.log` (ротация >2 МБ → `.1`) |
| лог Pi-агента | `/var/log/pi-agent/dsh-watch-pi-<ts>.log` (600) |
| лог действий ops | `/var/log/x1o-dsh-ops.log` (JSONL: `ts`, `action`, `code`, `summary`, доп. поля) |
| отчёт diagnose | `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log` |
| блокировки | `/var/lock/x1o-dsh-ops.lock`, `/var/lock/x1o-dsh-watch.lock` |

## `x1o-dsh-ops` — allowlist для Pi и ручного использования

```bash
x1o-dsh-ops status [--json]          # read-only: dsh/nginx/HTTP 3080/load1/MemAvailable/watchdog/last_error
x1o-dsh-ops diagnose [--json]        # read-only отчёт в /var/log/pi-agent/ + сводка
x1o-dsh-ops logs [N]                 # journalctl -u dsh -n N (по умолчанию 80), маскировано
x1o-dsh-ops restart [--reason R] [--dry-run] [--json]
x1o-dsh-ops guard [--json]           # x1o-plugin-guard.sh, таймаут 180 с
x1o-dsh-ops profile-fix [--json]     # x1o-profile-doctor.sh --fix, таймаут 120 с
x1o-dsh-ops repair [--reason R] [--dry-run] [--json]
```

`status` по умолчанию печатает текст, `--json` — JSON. `status`/`diagnose`/`logs` ничего не меняют
в системе (только пишут свой лог/отчёт).

### `restart` — критерии и коды

- `flock -n /var/lock/x1o-dsh-ops.lock` (не более одного действия одновременно).
- Rate limit: **не более 3 рестартов за скользящий час** (`restarts.json`).
- Ресурсы: **load1 < 8** и **MemAvailable > 600 МБ**, иначе отказ (без `systemctl restart`).
- `systemctl restart dsh`, затем ожидание до **30 с**: `dsh` active И HTTP `127.0.0.1:3080` = 401/200.
- Успех: запись в `restarts.json`, JSONL в `/var/log/x1o-dsh-ops.log`, `x1o-note` с фактом.
- Неудача: запись попытки (лимит расходуется), JSONL, маскированная выдержка журнала (30 строк) в
  выводе/JSON, код 5. `x1o-note` не вызывается.
- Коды: `0` — успех/dry-run OK; `1` — общая ошибка; `2` — занята блокировка; `3` — rate limit;
  `4` — отказ по ресурсам; `5` — рестарт не привёл к готовности.

### `repair` — последовательность

1. `status` (read-only). Если healthy — действий нет.
2. Иначе `restart` (с теми же лимитами/ресурсами); после — `status`.
3. Если всё ещё плохо — `guard`, затем `profile-fix`; после — `status` (пауза `SETTLE_SEC`, по
   умолчанию 2 с).
4. Если `restart` был отклонён лимитом (код 3) или ресурсами (код 4) — **`guard` пропускается**,
   чтобы его внутренний `systemctl restart` не обходил лимит/ресурсный guard; `profile-fix`
   выполняется. Это осознанное консервативное решение.
5. Если восстановлено — код 0; если нет — код 1, итог и рекомендации владельцу (в т.ч. staged
   `x1o-dsh-core-reinstall` только владельцем при `203/EXEC`/повреждении ядра).
6. Чего не делает: `npm install -g`, правка ядра, `x1o-dsh-core-reinstall`, удаление сессий,
   ручная правка профиля, перезагрузка VPS.

### Маскирование

Весь вывод/логи/отчёты проходят через `mask()`: замена точных значений из `/run/x1o/secrets.env`
(+ `/etc/dsh/dsh-github.env`) на `***`, а также шаблоны `token=...`, `Authorization`,
`Cookie`/`Set-Cookie`, `Bearer ...`, `PASSWORD=...`, `api_key=...`, Telegram bot token, `sk-...`,
GitHub PAT, JWT. В живом журнале DSH есть строки с `token=...` и `PASSWORD=...` — проверено, что
`x1o-dsh-ops logs 500`, `diagnose` и отчёт не содержат сырых значений (см. «Проверки»).

## `x1o-dsh-watch` — сторож и автономный ремонт

```bash
x1o-dsh-watch            # один тик (таймер / ручной запуск)
x1o-dsh-watch --dry-run  # только проба и план (JSON); без restart/Pi/Telegram/записи состояния/лога
```

Проба: `systemctl is-active dsh` + HTTP `127.0.0.1:3080` (timeout 5 с, ожидаем 401 или 200).
`healthy = active AND HTTP 401/200`.

### Логика

- **healthy** → `consecutive_failures = 0`; если был активный инцидент — запись восстановления в лог
  и одно сообщение в Telegram (`chat_id=418179821`); `last_alert_kind="recovery"`.
- **service не active** (`failed`/`inactive`/`activating`/`deactivating`/`unknown`) → инцидент и
  **немедленная** попытка `x1o-dsh-ops restart` (если разрешает rate limit сторожа).
- **active, но HTTP не 401/200** (timeout/refused/5xx/...) → ждём **2 подряд** неудачные пробы
  (~4 мин при таймере 2 мин), затем `x1o-dsh-ops restart`; если не помогло — Pi-агент.
- Если рестарт не помог и **не** был отклонён лимитом/ресурсами/блокировкой (коды 2/3/4) → запуск
  Pi-агента. Если рестарт отклонён (2/3/4) — Pi не запускается, одно уведомление `blocked`
  владельцу, чтобы не обходить лимиты и не добавлять нагрузку при перегрузке VPS.
- После Pi-агента — повторная проба; при успехе — recovery-сообщение, при неудаче — запись
  `ERROR` в лог и активный инцидент (повторные алерты не спамятся).

### Rate limit ремонтов (сторож)

- Не чаще **1 цикла ремонта в 10 минут** и **не более 3 циклов в час** (`repair_attempts[]`,
  скользящее окно). Цикл = `restart` (+ `Pi`, если рестарт не помог); таймстамп цикла — начало
  цикла. При исчерпании — только лог/алерт, без restart/Pi.
- Внутри `x1o-dsh-ops restart` действует собственный лимит 3/час; ручные рестарты расходуют его.

### Pi-агент

- Команда: `timeout` (в Python: `Popen` + kill группы процессов) 300 с:
  `/usr/local/bin/pi-agent-run /usr/bin/pi -p "<prompt>" --provider deepseek --model deepseek-flash --thinking high --no-session`
  (cwd `/root`, env из `pi-agent-run`, ключи не печатаются).
- **Выбран `--no-session`**: каждый инцидент независим, без накопления stale-контекста и без
  риска «залипшей» истории; полный вывод каждого запуска сохраняется в
  `/var/log/pi-agent/dsh-watch-pi-<ts>.log` (маскируется, 600). При необходимости истории можно
  задать `X1O_DSH_WATCH_PI_SESSION_ID=<id>` — тогда используется `--session-id <id>` вместо
  `--no-session`.
- Prompt (факты + указание прочитать skill и runbook, диагностика через `x1o-dsh-ops`, безопасный
  ремонт, краткий отчёт) — см. `_pi_prompt()` в `x1o-dsh-watch`.
- Таймаут: SIGTERM группе, затем SIGKILL; `exit=124`, `timed_out=true`, лог сохраняется.
- Если Pi вернул отчёт, но DSH всё ещё нездоров — инцидент остаётся активным, `repair_attempts`
  фиксирует неудачу.

### Telegram

- Одно сообщение на **переход состояния**: `alarm` (начало инцидента), `escalated` (подключён
  Pi-агент), `blocked` (ремонт ограничен лимитом/ресурсами), `recovery` (восстановление).
  `state.last_alert_kind` + `incident_active` не дают дублировать при каждом тике.
- `chat_id=418179821`, ≤8 строк, `disable_web_page_preview=true`; токен — только
  `TELEGRAM_BOT_TOKEN` из `/run/x1o/secrets.env`, в лог/ошибки не попадает (ошибка отправки
  санитизируется: токен → `***`). Нет токена/ошибка сети — пишется WARN в лог, сторож не падает.
- В `--dry-run` Telegram не отправляется.

### Состояние `state.json`

`consecutive_failures`, `last_probe`, `last_probe_ok`, `last_ok_at`, `last_failure_at`,
`last_repair`, `repair_attempts[]`, `incident_active`, `incident_started_at`, `last_alert_kind`,
`last_alert_at`, `last_alert_sent`, `last_recovery_at`, `last_pi`. Запись атомарная (tmp + rename).

### Тестовые/аварийные env-переменные

Нужны для моков и стендов; в штатном юните не заданы (действуют значения по умолчанию):
`X1O_DSH_OPS_{UNIT,PROBE_URL,STATE_DIR,LOG,LOCK,DIAG_DIR,SECRETS,MAX_LOAD1,MIN_MEM_MB,MAX_RESTARTS_PER_HOUR,READY_TIMEOUT,RESTART_CMD_TIMEOUT,GUARD_TIMEOUT,PROFILE_FIX_TIMEOUT,PROBE_TIMEOUT,LOG_MAX_BYTES,SETTLE_SEC,GUARD_BIN,PROFILE_DOCTOR_BIN,CORE_CHECK_BIN,WATCHDOG_BIN,DSH_BIN,NOTE_BIN}`;
`X1O_DSH_WATCH_{UNIT,PROBE_URL,PROBE_TIMEOUT,STATE_DIR,LOG,LOCK,SECRETS,CHAT_ID,TG,TG_API,LOG_MAX_BYTES,OPS_BIN,PI_RUN,PI_BIN,PI_PROVIDER,PI_MODEL,PI_THINKING,PI_TIMEOUT,PI_LOG_DIR,PI_SESSION_ID,PI_CWD,PI_SETTLE_SEC,REPAIR_COOLDOWN_SEC,REPAIR_MAX_PER_HOUR,OPS_RESTART_TIMEOUT}`.
Команды (`systemctl`, `journalctl`, `x1o-plugin-guard.sh`, `x1o-profile-doctor.sh`,
`x1o-core-integrity.sh`, `x1o-hang-watchdog`, `dsh`, `x1o-note`) ищутся через PATH — это
используется для моков; в юните PATH стандартный.

## Включение (делает lead после проверки)

```bash
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/x1o-dsh-watch.service /etc/systemd/system/x1o-dsh-watch.timer
systemctl enable --now x1o-dsh-watch.timer
systemctl list-timers x1o-dsh-watch.timer
journalctl -u x1o-dsh-watch.service -n 20 --no-pager
# затем: x1o-note "…" и запись в runbook 12v/12upd (делает lead)
```

Не включать таймер, пока не проверены `--dry-run` и юниты. `x1o-note` в рамках подготовки
контура не вызывался.

## Проверки (что реально выполнено 16.12.2026)

- `python3 -m py_compile` (через `PYTHONPYCACHEPREFIX` в `/tmp`, без мусора в `/usr/local/sbin`):
  оба скрипта — OK.
- `x1o-dsh-ops status` / `--json` на живом DSH: `dsh=active`, HTTP `401` (~14–43 мс), `nginx=active`,
  `healthy=true`, `load1≈3.9–4.4`, `MemAvailable≈1.7–1.8 ГБ`, `hang_watchdog` ok.
- `x1o-dsh-ops diagnose` на живом DSH: отчёт
  `/var/log/pi-agent/dsh-ops-diagnose-20261216-153616.log`; `version=0.3.0-rc.3`, `core_rc=0`
  («ядро не изменено (11481 файлов)»), `profile_ok=True`, `failed_units=0`, `healthy=True`.
- `x1o-dsh-ops logs 500` на живом журнале: найдено 15 `token=***` и 11 `PASSWORD=***`; сырых
  значений и секретов из `secrets.env` в выводе нет; отчёт diagnose — 0 утечек.
- Mask-юнит-тест с синтетическим `secrets.env`: `token=`, `Authorization: Bearer`, `Cookie`,
  `PASSWORD=`, `CC_DASH_PASSWORD=...`, Telegram token, JWT, standalone-секрет — маскируются;
  `ops.mask == watch.mask`.
- `x1o-dsh-watch --dry-run` дважды на живом DSH: `healthy=true`, HTTP 401, `actions=["none"]`,
  `writes=false`; `state.json`/`dsh-watch.log` не создаются.
- `x1o-dsh-ops`/`x1o-dsh-watch` логика на моках (`systemctl`, `journalctl`, `x1o-note`,
  тестовый HTTP-сервер, mock `x1o-dsh-ops`/Pi, локальный mock Telegram Bot API): 38 проверок в
  первом прогоне (ops 19 + watch 19) + 23 повторных после усиления маскирования (JSON-ключи,
  busy-lock) — все PASS. Сценарии: inactive → alarm+restart → recovery; active+HTTP-down → wait →
  2-я проба restart → Pi (успех/неудача/таймаут с kill); rate limit 10 мин и 3/час; отказ ресурсов
  (без запуска Pi); `repair` (restart / guard+profile-fix / guard пропущен при отказе ресурсов,
  рекомендации); busy-lock; `--dry-run` без записи; ротация лога >2 МБ; Telegram — ровно по одному
  сообщению на переход (alarm → blocked → recovery), без дублей при равном состоянии, ≤8 строк,
  `chat_id=418179821`, без утечки токена даже при сетевой ошибке. Живой DSH при этом не
  перезапускался (все mock-прогоны — с временными state/log/lock/URL).
- `x1o-plugin-guard.sh` через `x1o-dsh-ops guard` **запущен на живом DSH** 16.12.2026 ~15:38 MSK:
  `ok=true`, `changed=0`, вывод — `профиль отделён от ядра`, `llm-deepseek: патч порядка блоков на
  месте`, `ядро DSH соответствует манифесту`, `memory-hub: уже отключено`, `i18n: заменено
  литералов: 0`, `deepseek-plugin: уже пропатчено`, `Telegram: стартовое уведомление отключено`,
  `изменений: 0`. MainPID dsh до/после — `272619` (не менялся), HTTP 401; `x1o-note` не
  вызывался (CHANGED=0). До запуска проверены no-op условия (подписи моделей уже id, патчи на
  месте, memory-hub отключён, `engines.dsh` на месте).
- `systemd-analyze verify /etc/systemd/system/x1o-dsh-watch.{service,timer}` — `rc=0` (только
  посторонние предупреждения про `xfs_scrub_all`/`system-xfs_scrub.slice`); `systemctl daemon-reload`
  — OK; юниты загружены: `x1o-dsh-watch.service` static, `x1o-dsh-watch.timer` disabled (не
  включён/не стартовал; `list-timers` — 0).
- `x1o-dsh-watch --dry-run` после guard: healthy=true, HTTP 401, `actions=["none"]`,
  `writes=false`; `/var/lib/x1o-dsh-watch/` пуст (state не создан), `/var/log/pi-agent/dsh-watch.log`
  ещё нет (появится при первом реальном тике таймера).
- `x1o-core-integrity.sh check` после работ — «ядро не изменено (11481 файлов)»;
  `x1o-profile-doctor --json` — `ok=true`; runbook (`/etc/x1o/runbook.md`, mtime 15:09) и
  `/root/.dsh/AGENTS.md` (mtime 13:51) не изменялись.

### Текущее состояние после проверок

- `/var/lib/x1o-dsh-watch/` и `/var/lib/x1o-dsh-ops/` пусты (state/restarts появятся при первом
  реальном тике таймера / первом реальном перезапуске).
- `/var/log/x1o-dsh-ops.log` содержит записи тестовых/диагностических вызовов 16.12
  (`status`, `logs`, `diagnose`, `guard`) — это штатный JSONL-лог, не ошибки.
- `/var/log/pi-agent/` содержит два отчёта `dsh-ops-diagnose-20261216-153616.log` и
  `dsh-ops-diagnose-20261216-154035.log` (read-only диагностика).
- `dsh.service` PID 272619, active, HTTP 401; `x1o-dsh-watch.timer` — disabled/inactive,
  не запускался; `x1o-note` не вызывался (runbook/AGENTS не изменялись).

## Честно: что НЕ проверено

- **Реальный ремонт живого DSH** (`restart`/`repair`/Pi-агент по-настоящему) — запрещено
  постановкой (прервал бы активные сессии); проверено только моками и `--dry-run`.
- **Реальный вызов Pi-агента** (`pi -p ...` с LLM) — не запускался (чтобы не тратить токены и не
  трогать DSH); проверены `pi --version` (1.10.0), `pi --list-models deepseek` (`deepseek-flash`,
  `deepseek-v4-pro`), формат команды и `pi-agent-run`; discovery skill Pi опирается на
  документированный `<agent-dir>/skills/` (`/root/.pi/agent/skills/`), плюс `settings.json` уже
  подключает `/root/.dsh/skills`. Живой прогон «Pi читает skill и чинит DSH» не выполнялся —
  проверено только моками (`fake-pi-run`).
- **Реальная отправка Telegram** из сторожа — не выполнялась (чтобы не спамить владельца);
  проверен парсинг токена, маскирование, формирование сообщений и переходы состояний на моках.
  Токен в `/run/x1o/secrets.env` присутствует (проверено по имени ключа, без печати значения).
- **Отказ/зависание DSH в бою** — не эмулировались на живом сервисе; сценарии проверены на
  временном HTTP-сервере и mock-`systemctl`/mock-`x1o-dsh-ops`.
- **Таймер** не включён и не стартовал; `Persistent=true` поведение после простоя не проверялось.
- **Поведение Pi-skill в реальном запуске** (чтение skill, вызов `x1o-dsh-ops`) — не проверялось
  живым агентом.

## Риски и mitigations

- Ложное срабатывание (кратковременный таймаут) → для active+HTTP-down ждём 2 пробы; для
  `failed`/`inactive` рестарт немедленный (systemd `Restart=always` обычно уже пробует сам, но
  наш рестарт ограничен 3/час и ресурсами).
- Рестарт прерывает активные ходы DSH → лимит 3/час, cooldown 10 мин, ресурсный guard; ручной
  `restart` — только осознанно.
- `guard` может сам перезапустить DSH при изменениях → вызывается только когда DSH уже нездоров
  (в `repair`) или вручную; при отказе рестарта по лимиту/ресурсам `guard` пропускается.
- Утечка секретов в логах → двойное маскирование (точные значения + шаблоны), проверено на живом
  журнале; `dsh-watch.log` и Pi-логи пишутся после `mask()`.
- Цикл «Pi чинит → не починил → следующий тик» → rate limit 1/10 мин, 3/час; после неудачи
  повторные алерты не отправляются; `last_repair`/`repair_attempts` видны в state.
- Двойной запуск → `flock` на `x1o-dsh-watch.lock`; при занятой блокировке тик пропускается.
- `TimeoutStartSec=420` > Pi 300 с + рестарт/диагностика; при зависании systemd убьёт юнит
  (дочерняя группа Pi получает kill по нашему таймауту 300 с).

## Живой E2E ремонта (16.12.2026, изолированный стенд)

Проведён на **реальном изолированном DSH** `dsh-e2e.service` (порт 3081, отдельный `DSH_HOME`,
минимальный профиль) — production `dsh.service` (порт 3080, PID 272619) не перезапускался.
Стенд и сценарии: `/opt/pi-agent/e2e/` (`run_e2e.py`, `README.md`, `E2E-REPORT.md`).

- **A. `x1o-dsh-ops repair`**: stop `dsh-e2e` → `repair --json` → active + HTTP 401 за 2.44 с; PASS.
- **B. `x1o-dsh-watch` авто-ремонт**: stop `dsh-e2e` → watchdog (inactive → restart) → recovery
  (`incident_active=false`, `last_alert_kind=recovery`) за 3.94 с; PASS.
- **C. `x1o-dsh-watch` → Pi fallback**: stop `dsh-e2e`; первый restart инжектированно падает
  (code 5, `ops-fail-once.sh`) → watchdog запускает headless Pi (`deepseek/deepseek-flash`) →
  Pi читает skill/runbook, `x1o-dsh-ops status/diagnose/logs`, `restart --reason "dezhurnyy: …"` →
  `dsh-e2e` поднят; Pi 17.4 с, exit 0, отчёт в `/var/log/pi-agent/e2e/dsh-watch-pi-20261216-162804.log`;
  recovery за 19.67 с; PASS.
- Production `dsh` PID до/после — `272619` (не менялся); Telegram в E2E отключён (`TG=0`).
- Защита production в стенде: PATH-обёртка `systemctl` блокирует restart/stop/start для `dsh`,
  `x1o-dsh-core-reinstall`/`x1o-note` подменены; все действия — с `X1O_DSH_OPS_UNIT=dsh-e2e` и
  `X1O_DSH_WATCH_UNIT=dsh-e2e`.

Ограничение: стенд — минимальный профиль, не production `web` с 19 плагинами; рестарт-путь,
systemd, HTTP-проба, ops, watchdog и Pi-эскалация — те же. Боевой рестарт production не
выполнялся (чтобы не прерывать активные сессии); при плановом окне — отдельно.

**Повторный полный прогон A+B+C (16:52–16:53):** PASS; A 6.61 с, B 4.45 с, C 23.9 с (Pi 21.7 с, exit 0); итоговый
отчёт — `/opt/pi-agent/e2e/E2E-REPORT.md` (`results-20261216-165241.json`); production PID 272619 не менялся.
