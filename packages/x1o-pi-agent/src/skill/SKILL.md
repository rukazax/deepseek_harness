---
name: x1o-dsh-repair
description: "Use when DSH on x1o.ru is unavailable or hung — x1o-dsh-watch alarm, «DSH недоступен/завис», HTTP 127.0.0.1:3080 not 401/200, dsh.service failed/inactive, 203/EXEC — diagnose with x1o-dsh-ops status/diagnose/logs and repair safely via restart/guard/profile-fix/repair; never edit DSH core, never npm -g, never reinstall without the owner."
license: MIT
compatibility: Требует VPS x1o.ru (Linux, root, systemd, python3), DSH и /usr/local/sbin/x1o-dsh-ops
metadata:
  author: x1o
  version: "1.0"
---

# DSH: безопасная диагностика и ремонт (x1o.ru)

## Когда применять

- Сторож `x1o-dsh-watch` сообщил об инциденте / передал управление дежурному инженеру.
- Владелец или мониторинг говорит: «DSH недоступен», «DSH завис», «/dsh/ не открывается»,
  `dsh.service` в `failed`/`inactive`, HTTP `127.0.0.1:3080` не отдаёт 401/200.
- В журнале `dsh.service` ошибки старта, в т.ч. `203/EXEC` (`/usr/bin/dsh: No such file or directory`).

## Факты

- DSH 0.3.0-rc.3, профиль `web`, слушает `127.0.0.1:3080`. **401 — норма** (жив); здоровье =
  `systemctl is-active dsh == active` И HTTP 3080 ∈ {200, 401}. nginx `/dsh/` за gate (`302` — норма),
  nginx/дашборд не трогать.
- Ядро `/usr/lib/node_modules/@deepseek-ai/dsh` — только чтение. Всё своё — в профиле
  `/root/.dsh/profiles/web` и скриптах вне ядра.
- Инструменты: `/usr/local/sbin/x1o-dsh-ops`, `x1o-core-integrity.sh check`,
  `x1o-profile-doctor.sh --json|--fix`, `x1o-plugin-guard.sh`, `x1o-hang-watchdog --status`,
  `x1o-note`.
- `x1o-hang-watchdog` — про перегрузку VPS (ребут >2 ч), не про DSH; только читать (`--status`),
  не вмешиваться и не перезагружать VPS.

## Диагностика (read-only, сначала)

1. `/usr/local/sbin/x1o-dsh-ops status` — служба, HTTP 3080 (код/латентность), nginx, load1,
   MemAvailable, состояние сторожа, последняя ошибка журнала (маскировано).
2. `/usr/local/sbin/x1o-dsh-ops diagnose` — отчёт в `/var/log/pi-agent/dsh-ops-diagnose-<ts>.log`:
   версия, юниты, journal tail 120 (маскировано), core-integrity, profile-doctor, watchdog,
   failed-юниты, диск/RAM. Запомни путь отчёта для ответа.
3. `/usr/local/sbin/x1o-dsh-ops logs 120` — журнал с маскировкой `token=`, `Authorization`, `Cookie`.
4. При необходимости: `/usr/local/sbin/x1o-core-integrity.sh check`,
   `/usr/local/sbin/x1o-profile-doctor.sh --json`, `/usr/local/sbin/x1o-hang-watchdog --status`,
   `systemctl --failed --no-legend --plain`, `df -h`, `free -m`.

## Безопасный ремонт (по возрастанию, без спешки)

1. **Перезапуск** (если не active или HTTP 3080 не 401/200/висит):
   `/usr/local/sbin/x1o-dsh-ops restart --reason "<причина>"` — сам проверяет лимит 3/час,
   `load1 < 8` и `MemAvailable > 600 МБ`, ждёт готовности до 30 с, пишет `x1o-note`. Сначала можно
   `--dry-run` (проверить лимиты/ресурсы без действия). После — снова `status`.
2. **Guard** (если после рестарта всё ещё плохо): `/usr/local/sbin/x1o-dsh-ops guard` — запускает
   `x1o-plugin-guard.sh` (идемпотентно; обычно «изменений: 0», но при изменениях может
   перезапустить DSH). После — `status`.
3. **Profile-fix**: `/usr/local/sbin/x1o-dsh-ops profile-fix` — только `x1o-profile-doctor.sh --fix`.
   После — `status`.
4. **Всю последовательность** можно выполнить одной командой: `/usr/local/sbin/x1o-dsh-ops repair`
   (`--dry-run` — только план; `--json` — машинный вывод). `repair` вызывает `restart`, затем при
   необходимости `guard` + `profile-fix`, повторяет проверку и возвращает рекомендации владельцу.
   Если `restart` отклонён лимитом/ресурсами, `guard` пропускается (не обходить лимит рестартов).
5. **Если не помогло** — не изобретать: вернуть владельцу отчёт с фактами, отчётом `diagnose`,
   состоянием `x1o-hang-watchdog`, и рекомендацией. Тяжёлое (`x1o-dsh-core-reinstall`) — только
   владелец/после подтверждения.

## Запрещено

- Редактировать ядро DSH, `sed`/патчи «на месте», копировать `@deepseek-ai/*` в профиль.
- `npm install -g @deepseek-ai/dsh` (инцидент 16.12: npm убрал `/usr/bin/dsh` → простой и 941×
  `203/EXEC`), любые `npm -g`; `x1o-dsh-core-reinstall` без явного решения владельца.
- Удалять сессии, править профиль/`cordis.patch.yml` руками, перезаписывать чужие скрипты.
- Перезагружать VPS, трогать nginx/дашборд, останавливать/менять `x1o-hang-watchdog`.
- Массовые рестарты DSH (лимит 3/час; перезапуск прерывает активные ходы сессий).
- Печатать секреты, `token=...`, `Authorization`, `Cookie`, токены из журнала/`secrets.env`.

## Куда смотреть

- `/etc/x1o/runbook.md`: **12v** (инцидент 16.12, staged-обновление, rc.3, откат), **12upd**
  (чек-лист обновления, патчи, «без ядра»), **12x** (автоматизации); AGENTS.md §15 и §41.
- `/var/log/pi-agent/dsh-ops-diagnose-*.log`, `/var/log/x1o-dsh-ops.log` (JSONL),
  `/var/log/pi-agent/dsh-watch.log`, `/var/lib/x1o-dsh-watch/state.json`,
  `/var/lib/x1o-dsh-ops/restarts.json`, `/opt/pi-agent/repair/README.md`.

## Отчёт и фиксация

- Верни краткий отчёт: **что проверено** (команды/коды/цифры), **что сделано**, **что осталось
  владельцу**, риски/непроверенное. Ссылайся на путь отчёта `diagnose` и лог Pi.
- После фактического ремонта (guard/profile-fix/Pi-действия) — `x1o-note "кратко: что и зачем"`.
  `x1o-dsh-ops restart` уже пишет `x1o-note` сам — не дублируй, если делал только перезапуск.
- Секреты не выводи; фрагменты журнала — только маскированные.
