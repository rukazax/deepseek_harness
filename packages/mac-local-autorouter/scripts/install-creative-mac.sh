#!/bin/bash
# Install creative engines/models on MacBook Air M5 (ai-nas user).
# Run from AI-NAS: ssh ai-nas@192.168.131.207 'bash -s' < install-creative-mac.sh
set -euo pipefail

STAGE="${STAGE:-/Users/ai-nas/LLM/models/creative}"
SRC="${SRC:-/srv/tank/LLM/MacBook-Air-M5-32GB/creative}"   # when run on AI-NAS copy first

echo "== 1. MLX (optional) =="
python3 -m pip install --user --quiet mlx-lm mlx-vlm 2>/dev/null || echo "mlx-lm: install manually"

echo "== 2. Creative models layout =="
mkdir -p "$STAGE"/{z-image-turbo,sdxl-base,musicgen-small,musicgen-medium,ltx-video-2b,t5xxl}
# copy from staging (run on AI-NAS: rsync -av $SRC/ ai-nas@mac:$STAGE/)
if [ -d "$SRC" ]; then
  cp -n "$SRC"/z-image-turbo/* "$STAGE/z-image-turbo/" 2>/dev/null || true
  cp -n "$SRC"/sdxl-base/* "$STAGE/sdxl-base/" 2>/dev/null || true
  cp -n "$SRC"/musicgen-small/* "$STAGE/musicgen-small/" 2>/dev/null || true
  cp -n "$SRC"/musicgen-medium/* "$STAGE/musicgen-medium/" 2>/dev/null || true
  cp -n "$SRC"/ltx-video-2b/* "$STAGE/ltx-video-2b/" 2>/dev/null || true
  cp -n "$SRC"/t5xxl/* "$STAGE/t5xxl/" 2>/dev/null || true
fi
ls -la "$STAGE"

echo "== 3. ComfyUI =="
echo "Source clone (staged on AI-NAS): /srv/tank/Software/Mac-AppleSilicon/ComfyUI (66 MB, commit 507b583)"
echo "  scp -r ComfyUI ai-nas@mac:~/LLM/engines/ ; cd ~/LLM/engines/ComfyUI && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python main.py"
echo "Desktop app: https://www.comfy.org/download (macOS Apple Silicon)"
echo "Models dirs: ComfyUI/models/{diffusion_models,text_encoders,vae,checkpoints,loras,audio_encoders}"
echo "Copy: z-image-turbo -> diffusion_models+text_encoders+vae; sdxl-base -> checkpoints; ltx-video-2b -> diffusion_models+upscalers; t5xxl -> text_encoders; musicgen/ace-step -> audio"

echo "== 4. Draw Things (manual download) =="
echo "Install: https://drawthings.ai/ (App Store or dmg); models: SDXL, FLUX.1-schnell, Z-Image"

echo "== 5. ACE-Step 1.5 =="
echo "macOS portable package (staged on AI-NAS): /srv/tank/Software/Mac-AppleSilicon/ACE-Step-1.5-mac.zip (533 MB)"
echo "  scp ACE-Step-1.5-mac.zip ai-nas@mac:~/LLM/engines/ && unzip ACE-Step-1.5-mac.zip"
echo "Source clone: /srv/tank/Software/Mac-AppleSilicon/ACE-Step-1.5 (commit 2e59c9d, MPS supported)"

echo "DONE (manual steps above)"
