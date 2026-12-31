#!/bin/bash
# Deploy Local AutoRouter (Blood) on MacBook Air M5 (ai-nas user).
#
# Step 1 (from AI-NAS): copy the package to the Mac:
#   scp -r /srv/tank/Software/Mac-AppleSilicon/autorouter-src ai-nas@192.168.131.140:~/LLM/engines/
#   scp /srv/tank/Software/Mac-AppleSilicon/autorouter.json ai-nas@192.168.131.140:~/LLM/engines/autorouter-src/
# Step 2 (from AI-NAS): run this script on the Mac:
#   ssh ai-nas@192.168.131.140 'bash -s' < deploy-autorouter-mac.sh
set -euo pipefail

BLOOD="$HOME/.blood/bin/blood"
SRC="$HOME/LLM/engines/autorouter-src"
BIN="$HOME/LLM/engines/autorouter/autorouter"
CFG="$HOME/LLM/configs/autorouter.json"

echo "== 1. Blood toolchain =="
if [ ! -x "$BLOOD" ]; then
  # GitHub releases are slow from the Mac (~20 KB/s). Prefer a locally staged archive:
  #   scp blood-0.0.28-macos-arm64.tar.gz blood-SHA256SUMS.txt blood-install.sh ai-nas@mac:~/LLM/engines/
  A="$HOME/LLM/engines"
  if [ -f "$A/blood-0.0.28-macos-arm64.tar.gz" ] && [ -f "$A/blood-SHA256SUMS.txt" ] && [ -f "$A/blood-install.sh" ]; then
    sh "$A/blood-install.sh" --version 0.0.28 --archive "$A/blood-0.0.28-macos-arm64.tar.gz" --checksums "$A/blood-SHA256SUMS.txt"
  else
    curl -fsSL https://blood-lang.org/install.sh | sh
  fi
fi
export PATH="$HOME/.blood/bin:$PATH"
blood --version

echo "== 2. Build autorouter =="
if [ ! -f "$SRC/main.blood" ]; then
  echo "ERROR: $SRC/main.blood not found — scp autorouter-src first (see header)"; exit 1
fi
mkdir -p "$HOME/LLM/engines/autorouter"
cd "$SRC"
blood pkg lock
blood check
blood lint || true
blood test
blood build
cp autorouter "$BIN"
ls -la "$BIN"

echo "== 3. Config =="
mkdir -p "$HOME/LLM/configs"
if [ -f "$SRC/autorouter.json" ]; then cp "$SRC/autorouter.json" "$CFG"; fi
python3 -c "import json; d=json.load(open('$CFG')); print('config ok:', len(d['models']), 'models')"

echo "== 4. LaunchDaemon =="
cat > /tmp/ru.x1o.autorouter.plist <<'PL'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>ru.x1o.autorouter</string>
  <key>UserName</key><string>ai-nas</string>
  <key>WorkingDirectory</key><string>/Users/ai-nas/LLM</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/ai-nas/LLM/engines/autorouter/autorouter</string>
    <string>--host</string><string>0.0.0.0</string>
    <string>--port</string><string>8801</string>
    <string>--config</string><string>/Users/ai-nas/LLM/configs/autorouter.json</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <!-- autorouter needs ~1088 sockets; default macOS soft limit 256 -> "Too many open files" -->
  <key>SoftResourceLimits</key><dict><key>NumberOfFiles</key><integer>8192</integer></dict>
  <key>HardResourceLimits</key><dict><key>NumberOfFiles</key><integer>8192</integer></dict>
  <key>StandardOutPath</key><string>/Users/ai-nas/LLM/logs/autorouter.log</string>
  <key>StandardErrorPath</key><string>/Users/ai-nas/LLM/logs/autorouter.err.log</string>
</dict>
</plist>
PL
sudo cp /tmp/ru.x1o.autorouter.plist /Library/LaunchDaemons/ru.x1o.autorouter.plist
sudo chown root:wheel /Library/LaunchDaemons/ru.x1o.autorouter.plist
sudo chmod 644 /Library/LaunchDaemons/ru.x1o.autorouter.plist
sudo launchctl bootout system/ru.x1o.autorouter 2>/dev/null || true
sudo launchctl bootstrap system /Library/LaunchDaemons/ru.x1o.autorouter.plist
sleep 2
sudo launchctl list | grep x1o || true

echo "== 5. Smoke test =="
curl -s -m 5 http://127.0.0.1:8801/health; echo
curl -s -m 5 http://127.0.0.1:8801/v1/models | python3 -c "import json,sys; d=json.load(sys.stdin); print('models:', [m['id'] for m in d['data']])"
curl -s -m 60 http://127.0.0.1:8801/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"2+2=? Ответь кратко."}],"max_tokens":32}' | head -c 400; echo

echo "== 6. Hermes provider (as rukazax) =="
H='/Applications/Hermes Agent.app/Contents/Resources/agent-payload/bin/hermes'
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set --force providers.local-autorouter '{"api":"http://127.0.0.1:8801/v1","name":"Local AutoRouter","api_key":null}'
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H rm -f /Users/rukazax/.hermes/provider_models_cache.json
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config get providers | tail -12
# Нативная интеграция: вместо встроенного local_runtime — AutoRouter/auto
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set local_runtime.enabled false || true
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set model.provider local-autorouter || true
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set model.default auto || true
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set model.base_url http://127.0.0.1:8801/v1 || true
echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config set model.api_mode chat_completions || true
# Плагин автозапуска: scp -r hermes-plugin-autostart ai-nas@mac:~/LLM/engines/ (до запуска скрипта)
PLUG="$HOME/LLM/engines/hermes-plugin-autostart"
if [ -f "$PLUG/plugin.yaml" ]; then
  echo "$SSHPASS" | sudo -S -p '' -u rukazax -H mkdir -p /Users/rukazax/.hermes/plugins/local-autorouter
  echo "$SSHPASS" | sudo -S -p '' -u rukazax -H cp "$PLUG/plugin.yaml" "$PLUG/__init__.py" /Users/rukazax/.hermes/plugins/local-autorouter/
  echo "$SSHPASS" | sudo -S -p '' -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" plugins enable local-autorouter || true
else
  echo "NOTE: $PLUG not found — scp hermes-plugin-autostart to $PLUG and re-run to enable autostart plugin"
fi
echo "DONE"
