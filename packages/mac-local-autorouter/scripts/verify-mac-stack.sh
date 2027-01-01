#!/bin/bash
# Verify the MacBook Air M5 local AI stack after a reboot (run on the Mac as ai-nas).
#   ssh ai-nas@192.168.131.140 'bash -s' < scripts/verify-mac-stack.sh
set -u

echo "== 1. LaunchDaemons =="
launchctl list | grep -E 'ru\.x1o\.(autorouter|llama-swap|fermion|comfyui|acestep)' || echo "MISSING daemons"

echo "== 2. Health =="
printf 'autorouter :8801  '; curl -s -m 3 http://127.0.0.1:8801/health; echo
printf 'llama-swap :8800  '; curl -s -m 3 http://127.0.0.1:8800/v1/models | head -c 60; echo
printf 'fermion    :8000  '; curl -s -m 3 http://127.0.0.1:8000/v1/models | head -c 60; echo
printf 'comfyui    :8188  '; curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/system_stats; echo
printf 'acestep    :8001  '; curl -s -m 3 http://127.0.0.1:8001/health | head -c 80; echo

echo "== 3. AutoRouter models =="
curl -s -m 5 http://127.0.0.1:8801/v1/models | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d['data']), [m['id'] for m in d['data']][:3])" 2>/dev/null || echo "FAILED"

echo "== 4. LAN bind =="
lsof -iTCP:8801 -sTCP:LISTEN -P 2>/dev/null | tail -2

echo "== 5. Hermes config (as rukazax) =="
H='/Applications/Hermes Agent.app/Contents/Resources/agent-payload/bin/hermes'
sudo -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config get model 2>/dev/null
sudo -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" config get local_runtime 2>/dev/null
sudo -u rukazax -H env HERMES_HOME=/Users/rukazax/.hermes "$H" plugins list --plain --no-bundled 2>/dev/null | grep -i autorouter || echo "plugin not listed"
echo "-- built-in llama-server :18434 (should be absent) --"
lsof -iTCP:18434 -sTCP:LISTEN -P 2>/dev/null | tail -1 || true

echo "== 6. llama-swap config =="
grep -c 'ttl: 300' ~/LLM/configs/llama-swap.yaml 2>/dev/null
grep -c 'spec-draft-n-max 3' ~/LLM/configs/llama-swap.yaml 2>/dev/null

echo "== 7. macOS privacy / Touch ID =="
defaults read com.apple.AdLib 2>/dev/null | grep -E 'allowApplePersonalizedAdvertising|allowIdentifierForAdvertising|forceLimitAdTracking' | tr '\n' ' '; echo
defaults read com.apple.SubmitDiagInfo 2>/dev/null | grep -E 'AutoSubmit|ThirdPartyDataSubmit' | tr '\n' ' '; echo
grep -c pam_tid /etc/pam.d/sudo_local 2>/dev/null
bioutil -r 2>/dev/null | grep -i 'unlock' | head -2

echo "== 8. Memory / swap =="
vm_stat | grep -E 'Pages free|Pages active' | head -2
sysctl vm.swapusage 2>/dev/null
echo "DONE"
