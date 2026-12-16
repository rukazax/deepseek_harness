#!/usr/bin/env bash
# x1o Pi-agent toolkit — idempotent installer for the x1o.ru VPS layout.
#
# WARNING: read README.md before running. On the live x1o.ru server everything
# is already configured (Pi, PI WEB, nginx /pi/, MCP, systemd, x1o-dsh-watch).
# Do NOT run this script on a live system without a backup of the affected
# paths. It never installs npm packages, never edits the DSH profile, never
# touches DSH core, /etc/x1o/runbook.md, the dashboard or secrets:
# it only copies the files from this package into the documented locations.
#
# Default is a dry run. Use --apply to actually install files.
#
# Usage:
#   ./install.sh [--apply] [--dry-run] [--force-configs] [--no-start]
#
#   --apply          install files, enable systemd units, reload nginx if safe
#   --dry-run        print the plan only (default; nothing is changed)
#   --force-configs  overwrite existing Pi/PI WEB configs (backup is kept)
#   --no-start       enable systemd units but do not start them
#   -h, --help       this help
#
# Backup of replaced files: /root/x1o/backups/x1o-pi-agent-<timestamp>/<abs path>
set -euo pipefail

PKG_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC="$PKG_DIR/src"
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/x1o/backups/x1o-pi-agent-$TS"

APPLY=0
FORCE_CONFIGS=0
START=1

usage() {
  sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1 ;;
    --dry-run) APPLY=0 ;;
    --force-configs) FORCE_CONFIGS=1 ;;
    --no-start) START=0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

say()  { printf '\n%s\n' "$*"; }
step() {
  if [ "$APPLY" -eq 1 ]; then
    printf '  $ %s\n' "$*"
    "$@"
  else
    printf '  [dry-run] %s\n' "$*"
  fi
}

backup() {
  local f="$1" b
  [ -e "$f" ] || return 0
  b="$BACKUP_DIR$f"
  if [ -f "$b" ] && cmp -s "$f" "$b"; then
    return 0
  fi
  mkdir -p "$(dirname "$b")"
  cp -p "$f" "$b"
  echo "  backup: $f -> $b"
}

# install_one <src> <dest> <mode> <kind>
#   kind = code   — always updated (backup of the previous file is kept)
#          doc    — policy/skill/service/nginx docs, updated with backup
#          config — created if missing; existing file is kept unless --force-configs
install_one() {
  local s="$1" d="$2" m="$3" kind="$4"
  [ -f "$s" ] || { echo "ERROR: missing source file: $s" >&2; exit 1; }
  if [ -e "$d" ]; then
    if cmp -s "$s" "$d"; then
      echo "  = $d (up to date)"
      return 0
    fi
    if [ "$kind" = "config" ] && [ "$FORCE_CONFIGS" -ne 1 ]; then
      echo "  ! $d exists and differs — kept (use --force-configs to overwrite; compare with src/${s#"$SRC"/})"
      return 0
    fi
    if [ "$APPLY" -eq 1 ]; then
      backup "$d"
    fi
  fi
  echo "  + $d (mode $m)"
  if [ "$APPLY" -eq 1 ]; then
    mkdir -p "$(dirname "$d")"
    install -m "$m" "$s" "$d"
  fi
}

cat <<'BANNER'
x1o Pi-agent toolkit — installer (x1o.ru layout)
================================================
ВАЖНО / IMPORTANT:
  * Прочитайте README.md (RU/EN) и сделайте бэкап перед установкой на живую систему.
  * На x1o.ru всё уже настроено — скрипт нужен для чистой установки/восстановления.
  * Скрипт НЕ ставит npm-пакеты (@earendil-works/pi-coding-agent, @jmfederico/pi-web),
    НЕ правит профиль DSH, ядро DSH, /etc/x1o/runbook.md, дашборд и секреты.
  * По умолчанию — dry-run (ничего не меняется). Для установки: ./install.sh --apply
BANNER
if [ "$APPLY" -eq 0 ]; then
  echo
  echo "РЕЖИМ: dry-run (план). Изменения не вносятся. Для установки: $0 --apply"
fi

if [ "$APPLY" -eq 1 ] && [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "ERROR: --apply требует root" >&2
  exit 1
fi

[ -d "$SRC" ] || { echo "ERROR: package sources not found: $SRC" >&2; exit 1; }

say "Предварительные проверки / preflight"
command -v python3 >/dev/null 2>&1 || echo "  WARN: python3 не найден (нужен Python 3.12, только stdlib)"
[ -f /run/x1o/secrets.env ] || echo "  WARN: /run/x1o/secrets.env не найден — Pi/DSH не получат ключи (см. README, «Секреты»)"
[ -f /etc/systemd/system/dsh.service ] || echo "  WARN: dsh.service не найден — ремонт/сторож будут работать вхолостую"
[ -f /etc/nginx/snippets/x1o-gate.inc ] || echo "  WARN: /etc/nginx/snippets/x1o-gate.inc не найден — /pi/ без шлюза не поднимать"
[ -f /usr/bin/pi ] || echo "  WARN: /usr/bin/pi не найден — сначала установите @earendil-works/pi-coding-agent@1.10.0 и @jmfederico/pi-web@1.202612.4"
echo "  backup dir: $BACKUP_DIR"

say "1/7 Python CLI, MCP-сервер x1o, мост и ремонт / bridge, MCP, repair"
install_one "$SRC/x1o_bridge.py"    /opt/pi-agent/x1o_bridge.py    0755 code
install_one "$SRC/tests/test_bridge.py" /opt/pi-agent/test_bridge.py 0755 code
install_one "$SRC/agent-link"       /usr/local/bin/agent-link      0755 code
install_one "$SRC/x1o-agent-mcp"    /usr/local/bin/x1o-agent-mcp   0755 code
install_one "$SRC/pi-agent-run"     /usr/local/bin/pi-agent-run    0755 code
install_one "$SRC/x1o-dsh-ops"      /usr/local/sbin/x1o-dsh-ops    0755 code
install_one "$SRC/x1o-dsh-watch"    /usr/local/sbin/x1o-dsh-watch  0755 code

say "2/7 Правила и скилл Pi / Pi rules and skill"
install_one "$SRC/AGENTS.pi.md"      /root/.pi/agent/AGENTS.md                        0644 doc
install_one "$SRC/skill/SKILL.md"    /root/.pi/agent/skills/x1o-dsh-repair/SKILL.md   0644 doc
install_one "$SRC/rules/43-pi-agent.md" /etc/x1o/rules/43-pi-agent.md                 0644 doc

say "3/7 Конфиги Pi и PI WEB (создаются, если отсутствуют) / configs (create only if missing)"
install_one "$SRC/pi-settings.example.json"   /root/.pi/agent/settings.json           0644 config
install_one "$SRC/mcp.example.json"           /root/.pi/agent/mcp.json               0644 config
install_one "$SRC/pi-web-config.example.json" /root/.config/pi-web/config.json        0644 config

say "4/7 systemd-юниты / systemd units"
install_one "$SRC/systemd/pi-web-sessiond.service" /etc/systemd/system/pi-web-sessiond.service 0644 doc
install_one "$SRC/systemd/pi-web-server.service"   /etc/systemd/system/pi-web-server.service   0644 doc
install_one "$SRC/systemd/x1o-dsh-watch.service"   /etc/systemd/system/x1o-dsh-watch.service   0644 doc
install_one "$SRC/systemd/x1o-dsh-watch.timer"     /etc/systemd/system/x1o-dsh-watch.timer     0644 doc
step systemctl daemon-reload
step systemctl enable pi-web-sessiond.service pi-web-server.service x1o-dsh-watch.timer
if [ "$START" -eq 1 ]; then
  step systemctl start pi-web-sessiond.service pi-web-server.service x1o-dsh-watch.timer
else
  echo "  --no-start: юниты включены, но не запущены"
fi

say "5/7 nginx-сниппет /pi/ (сайт НЕ правится) / nginx snippet (site config untouched)"
install_one "$SRC/nginx/pi-location.conf" /etc/nginx/snippets/pi-location.conf 0644 doc
NGINX_INCLUDED=0
if grep -Rqs 'snippets/pi-location.conf' /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null; then
  NGINX_INCLUDED=1
fi
if [ "$APPLY" -eq 1 ]; then
  if command -v nginx >/dev/null 2>&1; then
    if nginx -t; then
      if [ "$NGINX_INCLUDED" -eq 1 ]; then
        if [ "$START" -eq 1 ]; then
          step systemctl reload nginx
        fi
      else
        echo "  ВНИМАНИЕ: include /etc/nginx/snippets/pi-location.conf не найден в sites-enabled/conf.d."
        echo "  Добавьте его в server-блок x1o.ru, затем: nginx -t && systemctl reload nginx"
      fi
    else
      echo "  ВНИМАНИЕ: nginx -t не прошёл — reload не выполняется, разберитесь с конфигом."
    fi
  else
    echo "  ВНИМАНИЕ: nginx не установлен — сниппет лежит в /etc/nginx/snippets/pi-location.conf."
  fi
else
  echo "  [dry-run] nginx -t; если include уже есть — systemctl reload nginx, иначе добавить include вручную"
  if [ "$NGINX_INCLUDED" -eq 1 ]; then
    echo "  include уже присутствует в nginx-конфиге"
  else
    echo "  include не найден — после --apply добавьте в server-блок x1o.ru:"
    echo "    include /etc/nginx/snippets/pi-location.conf;"
    echo "    затем: nginx -t && systemctl reload nginx"
  fi
fi

say "6/7 Часть DSH (вручную) / DSH part (manual)"
cat <<'DSH'
  * Установите пакет как DSH-bundle или добавьте блок из cordis.patch.yml в
    /root/.dsh/profiles/web/cordis.patch.yml (id: mcp-x1o). MCP-строка подхватывается HMR,
    перезапуск DSH не нужен. Учтите: в профиле уже может быть mcp-x1o — не дублировать.
  * Пакеты Pi/PI WEB (если ещё не установлены):
      npm install -g @earendil-works/pi-coding-agent@1.10.0 @jmfederico/pi-web@1.202612.4
  * Секреты (DEEPSEEK_API_KEY, ZAI_CODING_KEY, TELEGRAM_BOT_TOKEN) — только в
    /run/x1o/secrets.env; в файлы пакета они не входят.
DSH

say "7/7 Проверка / verify"
cat <<'VERIFY'
  systemctl is-active pi-web-sessiond pi-web-server x1o-dsh-watch.timer
  ss -ltnp | grep 8504                      # должен быть только 127.0.0.1
  curl -s http://127.0.0.1:8504/api/pi-web/health
  agent-link health
  /usr/local/bin/pi-agent-run /usr/bin/pi mcp list
  /usr/local/sbin/x1o-dsh-ops status
  /usr/local/sbin/x1o-dsh-watch --dry-run
  /opt/pi-agent/test_bridge.py --reuse-dsh  # создаёт тестовые сессии, см. README
  nginx -t
VERIFY

if [ "$APPLY" -eq 1 ]; then
  echo
  echo "Готово. Бэкап заменённых файлов: $BACKUP_DIR"
  echo "Тесты, живой DSH и секреты скрипт не трогал. Отчёт и ограничения — в README.md."
else
  echo
  echo "Это был dry-run. Повторите с --apply (и бэкапом), когда будете готовы."
fi
