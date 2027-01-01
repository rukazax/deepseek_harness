#!/bin/bash
# Setup creative engines on MacBook Air M5 (ai-nas user): ComfyUI + ACE-Step 1.5 API.
#
# Prerequisites (from AI-NAS):
#   rsync -av /srv/tank/LLM/MacBook-Air-M5-32GB/creative/ ai-nas@192.168.131.207:~/LLM/models/creative/
#   scp -r /srv/tank/Software/Mac-AppleSilicon/ComfyUI ai-nas@192.168.131.207:~/LLM/engines/
#   scp /srv/tank/Software/Mac-AppleSilicon/ACE-Step-1.5-mac.zip ai-nas@192.168.131.207:~/LLM/engines/
# Run on the Mac:
#   ssh ai-nas@192.168.131.207 'bash -s' < setup-creative-mac.sh
# Sudo password is read from stdin (first line) when SSHPASS is not exported.
set -euo pipefail

ENG="$HOME/LLM/engines"
MOD="$HOME/LLM/models/creative"
LOG="$HOME/LLM/logs"
PY="$ENG/ACE-Step-1.5/python_embeded/bin/python3.11"
mkdir -p "$LOG"

echo "== 1. ACE-Step 1.5 unpack =="
if [ ! -d "$ENG/ACE-Step-1.5" ] && [ -f "$ENG/ACE-Step-1.5-mac.zip" ]; then
  (cd "$ENG" && unzip -q -o ACE-Step-1.5-mac.zip)
fi
[ -x "$PY" ] || { echo "ERROR: $PY not found"; exit 1; }
"$PY" --version

echo "== 2. ComfyUI venv (reuse python_embeded 3.11 + torch) =="
cd "$ENG/ComfyUI"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv --system-site-packages .venv
fi
# comfyui-workflow-templates pulls ~1 GB of media wheels; it is optional (UI templates only).
grep -v 'comfyui-workflow-templates' requirements.txt > requirements-min.txt
.venv/bin/pip install -q -r requirements-min.txt
.venv/bin/python -c "import comfy; print('comfy ok')"

echo "== 3. Model symlinks =="
cd "$ENG/ComfyUI/models"
ln -sf "$MOD/sdxl-base/sd_xl_base_1.0.safetensors" checkpoints/sd_xl_base_1.0.safetensors
ln -sf "$MOD/z-image-turbo/z_image_turbo_int8_convrot.safetensors" diffusion_models/z_image_turbo_int8_convrot.safetensors
ln -sf "$MOD/z-image-turbo/qwen_3_4b_fp8_mixed.safetensors" text_encoders/qwen_3_4b_fp8_mixed.safetensors
ln -sf "$MOD/t5xxl/t5xxl_fp16.safetensors" text_encoders/t5xxl_fp16.safetensors
ln -sf "$MOD/z-image-turbo/ae.safetensors" vae/ae.safetensors
ln -sf "$MOD/ltx-video-2b/ltxv-2b-0.9.8-distilled.safetensors" diffusion_models/ltxv-2b-0.9.8-distilled.safetensors
ln -sf "$MOD/ltx-video-2b/ltxv-spatial-upscaler-0.9.8.safetensors" upscale_models/ltxv-spatial-upscaler-0.9.8.safetensors
ln -sf "$MOD/ltx-video-2b/ltxv-temporal-upscaler-0.9.8.safetensors" upscale_models/ltxv-temporal-upscaler-0.9.8.safetensors
ln -sfn "$MOD/ace-step" "$ENG/ACE-Step-1.5/checkpoints"

echo "== 4. LaunchDaemons (comfyui :8188, acestep :8001) =="
cat > /tmp/ru.x1o.comfyui.plist <<'PL'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>ru.x1o.comfyui</string>
  <key>UserName</key><string>ai-nas</string>
  <key>WorkingDirectory</key><string>/Users/ai-nas/LLM/engines/ComfyUI</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/ai-nas/LLM/engines/ComfyUI/.venv/bin/python</string>
    <string>main.py</string>
    <string>--listen</string><string>127.0.0.1</string>
    <string>--port</string><string>8188</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/Users/ai-nas/LLM/logs/comfyui.log</string>
  <key>StandardErrorPath</key><string>/Users/ai-nas/LLM/logs/comfyui.err.log</string>
</dict>
</plist>
PL
cat > /tmp/ru.x1o.acestep.plist <<'PL'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>ru.x1o.acestep</string>
  <key>UserName</key><string>ai-nas</string>
  <key>WorkingDirectory</key><string>/Users/ai-nas/LLM/engines/ACE-Step-1.5</string>
  <key>EnvironmentVariables</key>
  <dict>
    <!-- start_api_server_macos.sh fails with "No module named 'acestep'" without this -->
    <key>PYTHONPATH</key><string>/Users/ai-nas/LLM/engines/ACE-Step-1.5</string>
    <key>TOKENIZERS_PARALLELISM</key><string>false</string>
  </dict>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/ai-nas/LLM/engines/ACE-Step-1.5/python_embeded/bin/python3.11</string>
    <string>acestep/api_server.py</string>
    <string>--host</string><string>127.0.0.1</string>
    <string>--port</string><string>8001</string>
    <!-- default is 4B LM (8.4 GB from HF at ~44 KB/s); use the staged 1.7B -->
    <string>--lm-model-path</string><string>acestep-5Hz-lm-1.7B</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/Users/ai-nas/LLM/logs/ace-step.log</string>
  <key>StandardErrorPath</key><string>/Users/ai-nas/LLM/logs/ace-step.err.log</string>
</dict>
</plist>
PL
if [ -z "${SSHPASS:-}" ]; then read -r SSHPASS; fi
printf '%s\n' "$SSHPASS" | sudo -S -p '' bash -c '
  for n in comfyui acestep; do
    cp /tmp/ru.x1o.$n.plist /Library/LaunchDaemons/ru.x1o.$n.plist
    chown root:wheel /Library/LaunchDaemons/ru.x1o.$n.plist
    chmod 644 /Library/LaunchDaemons/ru.x1o.$n.plist
    launchctl bootout system/ru.x1o.$n 2>/dev/null || true
    launchctl bootstrap system /Library/LaunchDaemons/ru.x1o.$n.plist
  done
  launchctl list | grep ru.x1o || true
'

echo "== 5. Smoke tests =="
sleep 20
curl -s -m 5 http://127.0.0.1:8188/system_stats >/dev/null && echo "comfyui: up" || echo "comfyui: down"
curl -s -m 5 http://127.0.0.1:8001/health | head -c 200; echo
echo "DONE"
