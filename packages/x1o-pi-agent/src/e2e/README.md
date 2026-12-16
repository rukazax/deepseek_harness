# Живой E2E ремонта DSH (изолированный стенд)

**Назначение:** проверить реальные `x1o-dsh-ops` и `x1o-dsh-watch` (включая headless Pi) на
**настоящем DSH**, не прерывая production `dsh.service` (порт 3080) и активные сессии владельца.

## Стенд

- `dsh-e2e.service` (`/etc/systemd/system/dsh-e2e.service`, **disabled**, не автозапускается):
  `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, минимальный профиль `e2e`
  (`@deepseek-ai/dsh-base` + `@deepseek-ai/dsh-web-app`), `127.0.0.1:3081`, `Restart=no`.
- Все действия — только с env-overrides:
  `X1O_DSH_OPS_UNIT=dsh-e2e`, `X1O_DSH_OPS_PROBE_URL=http://127.0.0.1:3081/`,
  `X1O_DSH_WATCH_UNIT=dsh-e2e`, `X1O_DSH_WATCH_PROBE_URL=…3081/`, отдельные state/log/lock dirs
  (`/var/lib/x1o-dsh-ops-e2e/*`, `/var/lib/x1o-dsh-watch-e2e/*`, `/var/log/pi-agent/e2e/`),
  `X1O_DSH_WATCH_TG=0`, `X1O_DSH_OPS_NOTE_BIN=/bin/true`.
- **Защита production:** `PATH=/opt/pi-agent/e2e/bin:…`; обёртка `systemctl` блокирует
  `restart/stop/start/reload/kill/…` для `dsh`/`dsh.service` и `reboot/poweroff/halt`;
  `x1o-dsh-core-reinstall` и `x1o-note` подменены (заметки E2E — в `e2e/pi-notes.log`).
  `run_e2e.py` до/после сверяет `MainPID` production `dsh` — он не должен меняться.

## Сценарии (`run_e2e.py`)

| Сценарий | Что делает | Результат 16.12.2026 |
|---|---|---|
| A `ops_repair_live` | stop `dsh-e2e` → `x1o-dsh-ops repair --json` → active + HTTP 401 | PASS: rc=0, 2.44 с (повтор 6.61 с), actions=`['restart']` |
| B `watch_auto_repair_live` | stop `dsh-e2e` → `x1o-dsh-watch` (inactive → `restart`) → recovery | PASS: rc=0, 3.94 с (повтор 4.45 с), state `incident_active=false`, `last_alert_kind=recovery` |
| C `watch_pi_fallback_live` | stop `dsh-e2e`; первый restart инжектированно падает (`ops-fail-once.sh`, code 5) → watchdog эскалирует в headless Pi (`deepseek/deepseek-flash`) → Pi читает skill/runbook, `x1o-dsh-ops status/diagnose/logs`, `restart --reason …` → DSH e2e поднят → recovery | PASS: 19.67 с (повтор 23.9 с); Pi 17.4 с (повтор 21.7 с), exit 0; в логе Pi — реальные `x1o-dsh-ops` вызовы и отчёт; production PID 272619 не менялся |

Артефакты: `E2E-REPORT.md` (итоговый combined-прогон A+B+C 16:52–16:53, `results-20261216-165241.json`), `results-<ts>.json`, `/var/log/pi-agent/e2e/`
(`watch-*.log`, `ops-*.jsonl`, `dsh-ops-diagnose-*.log`, `dsh-watch-pi-*.log`).

## Повторить

```bash
/opt/pi-agent/e2e/run_e2e.py --only A,B      # без Pi (быстро)
/opt/pi-agent/e2e/run_e2e.py --only C        # с реальным Pi (до ~5 мин)
/opt/pi-agent/e2e/run_e2e.py                 # всё подряд
```
Стенд поднимается/останавливается скриптом; после прогона `dsh-e2e` inactive. Production
`dsh.service` не перезапускается и не останавливается. Перед прогоном проверь, что production
DSH healthy; при занятом `dsh-e2e`/порту 3081 — остановить старый экземпляр.

## Ограничения

- Это **изолированный** живой DSH (минимальный профиль), а не production-профиль `web` с 19
  плагинами. Рестарт-путь, systemd, HTTP-проба, `x1o-dsh-ops`, `x1o-dsh-watch`, Pi-эскалация —
  те же; различие только в unit/port/DSH_HOME и профиле. Production-рестарт не выполнялся,
  чтобы не прерывать активные сессии; при плановом окне можно провести отдельно.
- В сценарии C первая попытка restart инжектированно падает (wrapper), чтобы watchdog вызвал Pi;
  остальное — реальное (Pi, LLM, skill, ops, systemd, DSH).
- Telegram в E2E отключён (`X1O_DSH_WATCH_TG=0`); реальная отправка — только в production.
