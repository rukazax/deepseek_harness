#!/usr/bin/env bash
# x1o Pi-agent toolkit — idempotent installer for the x1o.ru VPS layout.
#
# WARNING: read README.md before running. On the live x1o.ru server everything
# is already configured (Pi, PI WEB, nginx /pi/, MCP, systemd, x1o-dsh-watch,
# Russian UI plugin, E2E stand). Do NOT run this script on a live system without
# a backup of the affected paths. It never installs npm packages, never edits the
# DSH profile, never touches DSH core, /etc/x1o/runbook.md, the dashboard or
# secrets: it only copies the files from this package into the documented
# locations. It also does NOT patch /usr/lib/node_modules (private-input is a
# separate manual step, see README).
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
# Testing aid (empty by default):
#   X1O_PI_AGENT_ROOT  destination prefix (e.g. /tmp/sandbox); files land under
#                      <root>/opt/..., <root>/etc/... and so on. systemctl/nginx
#                      are still looked up in PATH, so a sandbox must stub them.
#
# Backup of replaced files: /root/x1o/backups/x1o-pi-agent-<timestamp>/<abs path>
set -euo pipefail

PKG_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC="$PKG_DIR/src"
TS="$(date +%Y%m%d-%H%M%S)"
DEST_ROOT="${X1O_PI_AGENT_ROOT:-}"
DEST_ROOT="${DEST_ROOT%/}"
BACKUP_DIR="$DEST_ROOT/root/x1o/backups/x1o-pi-agent-$TS"

APPLY=0
FORCE_CONFIGS=0
START=1

usage() {
  sed -n '2,/^# Backup of replaced files/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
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
  b="$BACKUP_DIR${f#"$DEST_ROOT"}"
  if [ -f "$b" ] && cmp -s "$f" "$b"; then
    return 0
  fi
  mkdir -p "$(dirname "$b")"
  cp -p "$f" "$b"
  echo "  backup: $f -> $b"
}

# backup_any <file-or-dir-or-symlink> — recursive backup for trees and links.
backup_any() {
  local f="$1" b
  [ -e "$f" ] || [ -L "$f" ] || return 0
  b="$BACKUP_DIR${f#"$DEST_ROOT"}"
  mkdir -p "$(dirname "$b")"
  cp -a "$f" "$b"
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

# install_tree <src-dir> <dest-dir> [exclude-pattern ...]
# Copies a whole directory preserving modes/exec bits. Existing files that are
# not in the package (e.g. tools/backups, __pycache__) are left untouched.
install_tree() {
  local s="$1" d="$2"
  shift 2
  local -a tar_ex=()
  local pat
  for pat in "$@"; do
    tar_ex+=(--exclude="$pat")
  done
  [ -d "$s" ] || { echo "ERROR: missing source dir: $s" >&2; exit 1; }
  local changed=0 rel skip
  if [ -d "$d" ]; then
    # Compare only the files shipped in the package; extra files already present
    # at the destination (e.g. tools/backups, __pycache__, local notes) are kept.
    while IFS= read -r -d '' rel; do
      skip=0
      for pat in "$@"; do
        case "$rel" in
          "$pat"|*/"$pat"|"$pat"/*|*/"$pat"/*) skip=1; break ;;
        esac
      done
      if [ "$skip" -eq 1 ]; then
        continue
      fi
      if [ ! -f "$d/$rel" ] || ! cmp -s "$s/$rel" "$d/$rel" \
         || [ "$(stat -c '%a' "$s/$rel")" != "$(stat -c '%a' "$d/$rel")" ]; then
        changed=1
        break
      fi
    done < <(cd "$s" && find . -type f -print0)
    if [ "$changed" -eq 0 ]; then
      echo "  = $d (up to date)"
      return 0
    fi
    echo "  ~ $d (update from src/${s#"$SRC"/})"
    if [ "$APPLY" -eq 1 ]; then
      backup_any "$d"
    fi
  else
    echo "  + $d"
  fi
  if [ "$APPLY" -eq 1 ]; then
    mkdir -p "$d"
    tar -C "$s" "${tar_ex[@]}" -cf - . | tar -C "$d" -xf -
  fi
}

# install_link <target> <link> — idempotent symlink (existing object is backed up).
install_link() {
  local target="$1" link="$2" cur=""
  if [ -L "$link" ]; then
    cur="$(readlink "$link" 2>/dev/null || true)"
  fi
  if [ "$cur" = "$target" ]; then
    echo "  = $link -> $target (up to date)"
    return 0
  fi
  echo "  + $link -> $target"
  if [ "$APPLY" -eq 1 ]; then
    if [ -e "$link" ] || [ -L "$link" ]; then
      backup_any "$link"
      rm -rf -- "$link"
    fi
    mkdir -p "$(dirname "$link")"
    ln -s -- "$target" "$link"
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
    Патч private-input (в /usr/lib/node_modules) — отдельный ручной шаг, см. README.
  * dsh-e2e.service ставится, но НЕ включается: изолированный E2E-стенд запускается вручную.
  * По умолчанию — dry-run (ничего не меняется). Для установки: ./install.sh --apply
BANNER
if [ "$APPLY" -eq 0 ]; then
  echo
  echo "РЕЖИМ: dry-run (план). Изменения не вносятся. Для установки: $0 --apply"
fi
if [ -n "$DEST_ROOT" ]; then
  echo "DEST_ROOT=$DEST_ROOT (sandbox prefix; destination paths below include it)"
fi

if [ "$APPLY" -eq 1 ] && [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "ERROR: --apply требует root" >&2
  exit 1
fi

[ -d "$SRC" ] || { echo "ERROR: package sources not found: $SRC" >&2; exit 1; }

say "Предварительные проверки / preflight"
command -v python3 >/dev/null 2>&1 || echo "  WARN: python3 не найден (нужен Python 3.12, только stdlib)"
[ -f "$DEST_ROOT/run/x1o/secrets.env" ] || echo "  WARN: /run/x1o/secrets.env не найден — Pi/DSH не получат ключи (см. README, «Секреты»)"
[ -f "$DEST_ROOT/etc/systemd/system/dsh.service" ] || echo "  WARN: dsh.service не найден — ремонт/сторож будут работать вхолостую"
[ -f "$DEST_ROOT/etc/nginx/snippets/x1o-gate.inc" ] || echo "  WARN: /etc/nginx/snippets/x1o-gate.inc не найден — /pi/ без шлюза не поднимать"
[ -f "$DEST_ROOT/usr/bin/pi" ] || echo "  WARN: /usr/bin/pi не найден — сначала установите @earendil-works/pi-coding-agent@1.10.0 и @jmfederico/pi-web@1.202612.4"
echo "  backup dir: $BACKUP_DIR"

say "1/10 Python CLI, MCP-сервер x1o, мост и ремонт / bridge, MCP, repair"
install_one "$SRC/x1o_bridge.py"    "$DEST_ROOT/opt/pi-agent/x1o_bridge.py"    0755 code
install_one "$SRC/tests/test_bridge.py" "$DEST_ROOT/opt/pi-agent/test_bridge.py" 0755 code
install_one "$SRC/agent-link"       "$DEST_ROOT/usr/local/bin/agent-link"      0755 code
install_one "$SRC/x1o-agent-mcp"    "$DEST_ROOT/usr/local/bin/x1o-agent-mcp"   0755 code
install_one "$SRC/pi-agent-run"     "$DEST_ROOT/usr/local/bin/pi-agent-run"    0755 code
install_one "$SRC/pi"               "$DEST_ROOT/usr/local/bin/pi"              0755 code
install_one "$SRC/x1o-dsh-ops"      "$DEST_ROOT/usr/local/sbin/x1o-dsh-ops"    0755 code
install_one "$SRC/x1o-dsh-watch"    "$DEST_ROOT/usr/local/sbin/x1o-dsh-watch"  0755 code

say "2/10 Правила и скилл Pi / Pi rules and skill"
install_one "$SRC/AGENTS.pi.md"      "$DEST_ROOT/root/.pi/agent/AGENTS.md"                        0644 doc
install_one "$SRC/skill/SKILL.md"    "$DEST_ROOT/root/.pi/agent/skills/x1o-dsh-repair/SKILL.md"   0644 doc
install_one "$SRC/skills/x1o-project-workflow/SKILL.md" \
  "$DEST_ROOT/root/.pi/agent/skills/x1o-project-workflow/SKILL.md" 0644 doc
install_one "$SRC/skills/x1o-mcp-services/SKILL.md" \
  "$DEST_ROOT/root/.pi/agent/skills/x1o-mcp-services/SKILL.md" 0644 doc
install_one "$SRC/skills/x1o-media-ocr-voice/SKILL.md" \
  "$DEST_ROOT/root/.pi/agent/skills/x1o-media-ocr-voice/SKILL.md" 0644 doc
install_one "$SRC/rules/43-pi-agent.md" "$DEST_ROOT/etc/x1o/rules/43-pi-agent.md"                 0644 doc

say "3/10 Конфиги Pi и PI WEB (создаются, если отсутствуют) / configs (create only if missing)"
install_one "$SRC/pi-settings.example.json"   "$DEST_ROOT/root/.pi/agent/settings.json"           0644 config
install_one "$SRC/mcp.example.json"           "$DEST_ROOT/root/.pi/agent/mcp.json"               0644 config
install_one "$SRC/APPEND_SYSTEM.md"           "$DEST_ROOT/root/.pi/agent/APPEND_SYSTEM.md"       0644 config
install_one "$SRC/pi-web-config.example.json" "$DEST_ROOT/root/.config/pi-web/config.json"        0644 config

say "4/10 systemd-юниты / systemd units"
install_one "$SRC/systemd/pi-web-sessiond.service" "$DEST_ROOT/etc/systemd/system/pi-web-sessiond.service" 0644 doc
install_one "$SRC/systemd/pi-web-server.service"   "$DEST_ROOT/etc/systemd/system/pi-web-server.service"   0644 doc
install_one "$SRC/systemd/pi-web-server.service.d/10-ru-locale.conf" \
  "$DEST_ROOT/etc/systemd/system/pi-web-server.service.d/10-ru-locale.conf" 0644 doc
install_one "$SRC/systemd/pi-web-sessiond.service.d/20-kdbx-secrets.conf" \
  "$DEST_ROOT/etc/systemd/system/pi-web-sessiond.service.d/20-kdbx-secrets.conf" 0644 doc
install_one "$SRC/systemd/pi-web-server.service.d/20-kdbx-secrets.conf" \
  "$DEST_ROOT/etc/systemd/system/pi-web-server.service.d/20-kdbx-secrets.conf" 0644 doc
install_one "$SRC/systemd/x1o-dsh-watch.service"   "$DEST_ROOT/etc/systemd/system/x1o-dsh-watch.service"   0644 doc
install_one "$SRC/systemd/x1o-dsh-watch.timer"     "$DEST_ROOT/etc/systemd/system/x1o-dsh-watch.timer"     0644 doc
step systemctl daemon-reload
step systemctl enable pi-web-sessiond.service pi-web-server.service x1o-dsh-watch.timer
if [ "$START" -eq 1 ]; then
  step systemctl start pi-web-sessiond.service pi-web-server.service x1o-dsh-watch.timer
else
  echo "  --no-start: юниты включены, но не запущены"
fi

say "5/10 nginx-сниппет /pi/ (сайт НЕ правится) / nginx snippet (site config untouched)"
install_one "$SRC/nginx/pi-location.conf" "$DEST_ROOT/etc/nginx/snippets/pi-location.conf" 0644 doc
NGINX_INCLUDED=0
if grep -Rqs 'snippets/pi-location.conf' "$DEST_ROOT/etc/nginx/sites-enabled" "$DEST_ROOT/etc/nginx/conf.d" 2>/dev/null; then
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

say "6/10 Плагин русификации language-russian / Russian UI plugin"
install_tree "$SRC/plugins/language-russian" "$DEST_ROOT/opt/pi-agent/plugins/language-russian" backups __pycache__
install_link "$DEST_ROOT/opt/pi-agent/plugins/language-russian" "$DEST_ROOT/root/.pi-web/plugins/language-russian"
echo "  (плагин браузерный: перезагрузка вкладки; config.json и drop-in локали — в шагах 3–4)"

say "7/10 Документация / docs"
install_one "$SRC/PLUGIN_API_MIGRATION.md" "$DEST_ROOT/opt/pi-agent/PLUGIN_API_MIGRATION.md" 0644 doc
install_one "$SRC/runbook-12pi.md"         "$DEST_ROOT/opt/pi-agent/runbook-12pi.md"        0644 doc
install_one "$SRC/README-bridge.md"        "$DEST_ROOT/opt/pi-agent/README.md"              0644 doc
install_one "$SRC/repair/README.md"        "$DEST_ROOT/opt/pi-agent/repair/README.md"        0644 doc

say "8/10 Живой E2E-стенд ремонта DSH / live repair E2E stand (не включается) / disabled"
install_tree "$SRC/e2e" "$DEST_ROOT/opt/pi-agent/e2e" dsh-e2e.service
install_one "$SRC/e2e/dsh-e2e.service" "$DEST_ROOT/etc/systemd/system/dsh-e2e.service" 0644 doc
echo "  dsh-e2e.service установлен, но НЕ включён и НЕ запущен (изолированный стенд, порт 3081)."

say "9/10 Часть DSH и ручные шаги (вручную) / DSH part and manual steps"
cat <<'DSH'
  * Установите пакет как DSH-bundle или добавьте блок из cordis.patch.yml в
    /root/.dsh/profiles/web/cordis.patch.yml (id: mcp-x1o). MCP-строка подхватывается HMR,
    перезапуск DSH не нужен. Учтите: в профиле уже может быть mcp-x1o — не дублировать.
  * Пакеты Pi/PI WEB (если ещё не установлены):
      npm install -g @earendil-works/pi-coding-agent@1.10.0 @jmfederico/pi-web@1.202612.4
  * Секреты — только в /run/x1o/secrets.env (600, из KeePass через x1o-secrets.service);
    в файлы пакета они не входят. Pi получает ВСЕ переменные по умолчанию наравне с DSH:
    systemd drop-in 20-kdbx-secrets.conf у pi-web-sessiond/pi-web-server, pi-agent-run и
    обёртка /usr/local/bin/pi (CLI). Сейчас: JEV_API_KEY, DEEPSEEK_API_KEY,
    GITHUB_PERSONAL_ACCESS_TOKEN, TELEGRAM_BOT_TOKEN, ZAI_API_KEY/ZAI_CODING_KEY,
    CC_DASH_PASSWORD, DOC_DB_PASS, DOC_ADMIN_PASS; KeePass (kdbx) тоже доступен (root).
    Значения не печатать. После установки drop-in: systemctl daemon-reload; для sessiond
    drop-in применится при следующем старте (не перезапускать без нужды — он держит Pi-сессии);
    gateway pi-web-server можно перезапустить.
  * MCP Pi (все 16 серверов: memory-hub, x1o, ocr, markitdown, archive, arxiv, github,
    yandex, messengers, browser, playwright, wildberries, ozon, yandex_market, avito,
    aliexpress): если /root/.pi/agent/mcp.json уже существует, install.sh его НЕ перезаписывает.
    Добавьте серверы из src/mcp.example.json вручную (или замените файл, сделав бэкап), затем
    `pi mcp list` (должно быть 16 connected) и новый сеанс/`/reload`. Бэкап текущего конфига:
      cp -a /root/.pi/agent/mcp.json /root/x1o/backups/mcp.json.pre-allmcp-$(date +%Y%m%d-%H%M%S)
    В новом профиле (mcp.json отсутствует) файл создаётся из src/mcp.example.json.
  * Русификация PI WEB: в существующем /root/.config/pi-web/config.json должны быть
    defaultLocalization {ru, ru-RU, Europe/Moscow, h23} и plugins.language-russian.enabled=true
    (см. src/pi-web-config.example.json; скрипт не перезаписывает существующий config без
    --force-configs). Drop-in 10-ru-locale.conf включает enforcement; после его установки:
      systemctl daemon-reload && systemctl restart pi-web-server
    (перезапускается только gateway; pi-web-sessiond не трогать — он держит Pi-сессии).
  * Форма private-input переводится отдельным патчем установленного PI WEB (идемпотентно,
    с бэкапом; после обновления PI WEB — повторить):
      python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py
      python3 /opt/pi-agent/plugins/language-russian/tools/patch-private-input.py --check
  * Живой E2E-стенд (опционально, НЕ на production): systemctl start dsh-e2e.service, затем
      /opt/pi-agent/e2e/run_e2e.py --only A,B      # без Pi
      /opt/pi-agent/e2e/run_e2e.py --only C        # с реальным Pi
    после прогона dsh-e2e остаётся inactive; production dsh не перезапускается.
DSH

say "10/10 Проверка / verify"
cat <<'VERIFY'
  systemctl is-active pi-web-sessiond pi-web-server x1o-dsh-watch.timer
  ss -ltnp | grep 8504                      # должен быть только 127.0.0.1
  curl -s http://127.0.0.1:8504/api/pi-web/health
  agent-link health
  agent-link health --json                  # runtime_version / bridge_tested_version / version_matches
  pi mcp list                               # 16 MCP connected (memory-hub + 15 DSH MCP)
  which pi && pi --version                  # /usr/local/bin/pi → pi-agent-run
  systemctl show pi-web-sessiond pi-web-server -p EnvironmentFiles   # /run/x1o/secrets.env
  /usr/local/bin/pi-agent-run /usr/bin/pi mcp list
  /usr/local/sbin/x1o-dsh-ops status
  /usr/local/sbin/x1o-dsh-watch --dry-run
  /opt/pi-agent/test_bridge.py --reuse-dsh  # создаёт тестовые сессии, см. README
  cd /opt/pi-agent/plugins/language-russian && node tools/validate.mjs
  cd /opt/pi-agent/plugins/language-russian && \
    NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs
  systemctl is-active dsh-e2e || true       # стенд выключен, пока не запущен вручную
  /opt/pi-agent/e2e/run_e2e.py --only A,B   # после systemctl start dsh-e2e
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
