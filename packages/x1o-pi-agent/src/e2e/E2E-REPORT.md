# E2E ремонта DSH (живой изолированный стенд) — 2026-12-16T16:52:44+03:00

- Стенд: `dsh-e2e.service` (`http://127.0.0.1:3081/`), отдельный `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, профиль `e2e`.
- Production `dsh.service` (порт 3080): PID до `272619`, после `272619` — не менялся.
- Итог: **PASS**; JSON: `/opt/pi-agent/e2e/results-20261216-165241.json`.

## A_ops_repair_live — PASS

- До: e2e `{'active': 'inactive', 'http': '000'}`
- После: e2e `{'active': 'active', 'http': '401'}`
- `x1o-dsh-ops repair`: rc=0, elapsed=6.61s, summary=`restored; actions=['restart']; reason=live-e2e:A-ops-repair`

## B_watch_auto_repair_live — PASS

- До: e2e `{'active': 'inactive', 'http': '000'}`
- После: e2e `{'active': 'active', 'http': '401'}`
- `x1o-dsh-watch`: rc=0, elapsed=4.45s
- state: incident_active=False, last_alert_kind=recovery, last_pi=None

## C_watch_pi_fallback_live — PASS

- До: e2e `{'active': 'inactive', 'http': '000'}`
- После: e2e `{'active': 'active', 'http': '401'}`
- `x1o-dsh-watch`: rc=0, elapsed=23.9s
- state: incident_active=False, last_alert_kind=recovery, last_pi={'ts': '2026-12-16T16:53:22+03:00', 'exit': 0, 'timed_out': False, 'duration_s': 21.7, 'log': '/var/log/pi-agent/e2e/dsh-watch-pi-20261216-165322.log', 'summary': '**Что осталось владельцу** | - Ничего срочного. Действий владельца не требуется; это был E2E-инцидент с однократной инъекцией сбоя рестарта. | - При желании — проверить, что именно E2E-стенд (`dsh-e2e`, порт 3081) остаётся изолированным и не влияет на боевой `dsh.service`. Непроверенным осталось содержание страницы `/dsh/` через nginx (не открывал, вне рамок skill), но HTTP 401 и `active` подтверждают норму.'}
- Pi-лог: `/var/log/pi-agent/e2e/dsh-watch-pi-20261216-165322.log` (e2e=True, x1o-dsh-ops=True)

