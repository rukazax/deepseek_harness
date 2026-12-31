## 2026-12-31 — деплой на MacBook Air M5 + творческий стек

- `deploy-autorouter-mac.sh`: Blood ставится из локального архива (`--archive/--checksums`), если он есть (GitHub с Mac ~20 КБ/с); в plist добавлены `SoftResourceLimits`/`HardResourceLimits` `NumberOfFiles 8192` (без лимита autorouter падает с `Too many open files`); IP обновлён на 192.168.131.140.
- Новый `scripts/setup-creative-mac.sh`: распаковка ACE-Step 1.5, venv ComfyUI на `python_embeded` 3.11, симлинки моделей, LaunchDaemons `ru.x1o.comfyui` (:8188) и `ru.x1o.acestep` (:8001, `PYTHONPATH`, `--lm-model-path acestep-5Hz-lm-1.7B`).
- Проверено на MacBook: AutoRouter (auto/ручной/streaming), ComfyUI SDXL txt2img, ACE-Step mp3-генерация; 5 LaunchDaemons `ru.x1o.*`.

# Changelog

## 1.0.0 — 2026-12-31
- Local AutoRouter on Blood 0.0.28: `/v1/models`, `/v1/chat/completions` (stream/non-stream), `/health`, `/api/status`.
- Manual model selection + `auto` mode: 11 tiers (vision, creative_uncensored, hard, math, creative, code, agent, large, complex, simple, long), per-tier `reasoning_effort`.
- Config `config/autorouter.json`: 11 local models (llama-swap :8800 + Fermion :8000).
- Hermes integration without core changes: config provider `local-autorouter`; optional model-provider plugin.
- Deploy script `scripts/deploy-autorouter-mac.sh` (Blood install, build, config, LaunchDaemon :8801, Hermes provider, smoke test).
- Creative engines/models install script `scripts/install-creative-mac.sh`.
- Verified on AI-NAS: `blood check` ok, 8/8 tests, mock upstream (auto creative → m2 + effort medium; manual → m1; SSE streaming).
