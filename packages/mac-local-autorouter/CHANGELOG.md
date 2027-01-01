## 2026-12-31 — деплой на MacBook Air M5 + творческий стек

- `deploy-autorouter-mac.sh`: Blood ставится из локального архива (`--archive/--checksums`), если он есть (GitHub с Mac ~20 КБ/с); в plist добавлены `SoftResourceLimits`/`HardResourceLimits` `NumberOfFiles 8192` (без лимита autorouter падает с `Too many open files`); IP обновлён на 192.168.131.207.
- Новый `scripts/setup-creative-mac.sh`: распаковка ACE-Step 1.5, venv ComfyUI на `python_embeded` 3.11, симлинки моделей, LaunchDaemons `ru.x1o.comfyui` (:8188) и `ru.x1o.acestep` (:8001, `PYTHONPATH`, `--lm-model-path acestep-5Hz-lm-1.7B`).
- Проверено на MacBook: AutoRouter (auto/ручной/streaming), ComfyUI SDXL txt2img, ACE-Step mp3-генерация; 5 LaunchDaemons `ru.x1o.*`.

# Changelog

## 2027-01-01 — Hermes: исправлена ошибка reasoning_effort max для Muse Glimmer

- Причина: в `ui-preferences.json` для `llamacpp::muse-glimmer-30b-uncensored` стоял `effort=ultra` (Hermes шлёт `max`); chat template модели поддерживает только `low, medium, high, xhigh` → 400.
- Исправлено: preset → `xhigh` (бэкап `ui-preferences.json.bak-*`), `delegation.reasoning_effort` `max→xhigh` (`hermes config set`), удалены устаревшие `local-autorouter::*` пресеты, ключ `llamacpp::Qwen4-35B-A3B-UD-IQ4_XS` → `llamacpp::qwen4-35b-uncensored`.
- Шлюз перезапущен (после проверки отсутствия активного хода), llama-server снова на :18434 (9 моделей). Проверено: `hermes -z` → «Рейкьявик», `hermes -m muse-glimmer-30b-uncensored` → «Рейкьявик», `--reasoning xhigh` → «Хельсинки».
- Сообщение «Gateway shutting down» — следствие рестарта шлюза 14:11:47 во время длинного хода (42m40s); прерванный ход не возобновляется, запрос надо отправить заново.

## 2027-01-01 — все локальные модели в ~/.hermes/models; сервисы Mac переведены на единый каталог

- `~/LLM/models/creative` (61 ГБ: ComfyUI/ACE-Step) и `~/LLM/models/draft` (4.7 ГБ: Fermion/Neutrino-2) перенесены в `~/.hermes/models/creative` и `~/.hermes/models/draft`; `~/LLM/models` удалён.
- Владелец `rukazax:staff`; пользователю `ai-nas` выдан ACL на чтение `~/.hermes`, `~/.hermes/models`, `creative`, `draft` — сервисы (UserName ai-nas) читают модели оттуда.
- Обновлены: 8 симлинков ComfyUI (`~/LLM/engines/ComfyUI/models/*`), симлинк `ACE-Step-1.5/checkpoints`, `FERMION_MODEL_DIR` в `ru.x1o.fermion.plist`. Сервисы перезапущены (bootstrap).
- Проверено: `ru.x1o.comfyui` :8188 (200, видит `sd_xl_base_1.0.safetensors`), `ru.x1o.acestep` :8001 (health ok, `acestep-v15-turbo`), `ru.x1o.fermion` :8000 (200, `neutrino-2`); Hermes Local — 9 моделей, `hermes -z` → «Осло», `hermes --provider fermion -m neutrino-2` → «Копенгаген». Все сервисы слушают 127.0.0.1 (локально, без внешних соединений).

## 2027-01-01 — модели LLM перенесены в штатный каталог Hermes

- Все 9 GGUF-моделей (+ 3 mmproj) физически перенесены из `~/LLM/models/{agent,base,uncensored}` в `~/.hermes/models/` (стандартный путь Local Hermes); симлинки заменены реальными файлами, владелец rukazax:staff.
- Удалены пустые/лишние каталоги `~/LLM/models/{agent,base,uncensored}`, `~/.hermes/models/assets`, `~/LLM/configs` (Ollama Modelfile), устаревшие логи и бенч-скрипты.
- Остались `~/LLM/models/creative` (ComfyUI/ACE-Step) и `~/LLM/models/draft/Neutrino-2-mac` (Fermion).
- Проверено: `/v1/models` Hermes Local — 9 моделей; `hermes -z` → «Вена» (qwen4-35b-uncensored), `hermes -m cyber-ornith-9b` → «Stockholm»; Fermion :8000, ACE-Step :8001, ComfyUI :8188 — 200 OK.

## 2027-01-01 — AutoRouter удалён с Mac; модели перенесены в штатный Local Hermes

- **Local Hermes (вариант A):** 9 GGUF-моделей подключены симлинками в `~/.hermes/models/` (agent-venus-35b, cyber-ornith-9b, inkling-2-mini, lfm2.5-24b, loyal-puli-30b, muse-glimmer-30b-uncensored, qwen3.8-27b-base, qwen3.8-27b-uncensored, qwen4-35b-uncensored + mmproj для vision). `qwen4-35b-base` удалена (обе копии). `local_runtime.enabled=true`, `models_max=1`, `model.provider=llamacpp`, `model.default=qwen4-35b-uncensored`.
- **llama.cpp Hermes:** обновлён с b12969 до **b13875** (1.3.0-dev, 01.01.2027) — бинарь заменён в `~/.hermes/tools/llamacpp-metal-12969-darwin-arm64/` (пин приложения сохранён).
- **Neutrino-2:** отдельный провайдер `fermion` (:8000, модель `neutrino-2`); `fallback_providers = [fermion/neutrino-2]`.
- **Удалено с Mac:** AutoRouter (Blood) :8801, llama-swap :8800, llama.cpp b13805, Blood toolchain, конфиги/логи, Hermes-провайдер и плагин `local-autorouter`, скрипты `bench-autorouter.sh`/`verify-mac-stack.sh`/`optimize-mac.sh`. LaunchDaemons `ru.x1o.autorouter` и `ru.x1o.llama-swap` сняты.
- **Бенчмарк AutoRouter (перед удалением):** `/v1/models` median 0.2 ms; TTFB median 349 ms (direct 377, llama-swap 367); RSS 3.4 MB; бинарь 1.98 MB; старт 0.02 s. Аналоги: llama-swap (Go) 46.9 MB / 31.9 MB RSS / 0.46 s; минимальный Python-прокси 23.6 MB RSS / 0.8 ms. Вывод: Blood пригоден для небольших производительных сервисов (прокси/CLI), но экосистема незрелая — не как основной язык.
- **GitHub-репозиторий:** публикация отложена по решению владельца (нужно право `repository_creation=write` / ручное создание репо); исходники и материалы сохранены в пакете.

## 2027-01-01 — пикер Hermes: удалён провайдер Mac Local LLM; модели без нумерации

- Hermes (Mac): удалён провайдер `maclocal` («Mac Local LLM», :8800) из `providers`; `fallback_providers` переведён на `airouter/auto`; из `provider_models_cache.json` удалена запись `custom:http://127.0.0.1:8800/v1`, из `ui-preferences.json` — `maclocal` в `collapsed-providers` и `model-presets`; gateway перезапущен. llama-swap :8800 и AutoRouter не затронуты (llama-swap остаётся upstream AutoRouter).
- AutoRouter и llama-swap: убрана нумерация моделей (`01-qwen4-35b-base` → `qwen4-35b-base`, `06-qwen4-35b-uncensored` → `qwen4-35b-uncensored` и т.д.); обновлены `routes`, `config/autorouter.json`, `hermes-plugin`, README, bench-скрипт; кэш и UI-пресеты Hermes очищены от старых имён. Проверено: `hermes -m qwen4-35b-uncensored -z` → «Лиссабон», `/v1/models` — 11 моделей без номеров.

## 2027-01-01 — исправление ошибок Hermes с AutoRouter

- **Ошибка 1:** `ValueError: Model qwen4-35b-uncensored has a context window of 32,768 tokens, which is below the minimum 64,000 required by Hermes Agent`. Причина: Hermes требует ≥64K контекста для локальных моделей, а AutoRouter/llama-swap отдавали 32K. Исправлено: во всех моделях llama-swap `--ctx-size 32768` → `65536` (6 моделей), в `config/autorouter.json` context → 65536 (cyber-ornith-9b → 98304), Fermion `--ctx 65536`. Проверено: `hermes -m qwen4-35b-uncensored -z` → «Мадрид».
- **Ошибка 2:** `Model fallback: auto via custom could not respond (provider server error: Compute error.); using Qwen4-35B-A3B-UD-IQ4_XS via llamacpp`. Причина: Hermes fallback на встроенный `llamacpp` поднял второй llama-server (Qwen4-35B, ctx 98304) одновременно с llama-swap → Metal OOM → Compute error. Исправлено: `local_runtime.enabled=false`, `fallback_providers` → `maclocal/qwen3.8-27b-base`, встроенный llama-server остановлен, gateway перезапущен. Проверено: `hermes -z` → «Рим», ошибок в логах после 12:50 нет.
- **Важно:** при 64K контекста Qwen4-35B и dense 30B помещаются в 32 ГБ только если не запущен второй большой llama-server; `ttl: 300` выгружает модель после простоя.

## 2027-01-01 (после перезагрузки Mac) — проверка автозапуска и тесты

- Mac перезагружен 01.01 02:57; после входа владельца (08:48) все 5 LaunchDaemons `ru.x1o.*` поднялись автоматически: autorouter :8801 (`--host 0.0.0.0`), llama-swap :8800, fermion :8000, comfyui :8188, acestep :8001. Встроенный llama-server :18434 отсутствует (`local_runtime.enabled=false`).
- Hermes: `model.provider=local-autorouter`, `default=auto`, плагин `local-autorouter` enabled; `hermes -z "столица Японии?"` → «Токио».
- Бенчмарк AutoRouter: latency 1.57–1.83 с против 1.53–1.73 с у прямого llama-swap (накладные расходы ~0.1–0.25 с, в пределах шума); streaming SSE и 4 параллельных запроса работают; `auto` для «Напиши рассказ про кота» → Muse-Glimmer-1.5-30B (creative tier).
- `optimize-mac.sh`: `.metadata_never_index` в `~/LLM` (Spotlight не индексирует модели), настройки AdLib/SubmitDiagInfo и `pam_tid` подтверждены.
- IP Mac после перезагрузки снова `192.168.131.207` (был `.140`); ссылки в пакете обновлены.

## 2027-01-01 — удалённый доступ и нативная интеграция в Hermes

- AutoRouter: опция `--host` (IPv4, по умолчанию `127.0.0.1`; `0.0.0.0` — доступ с LAN для удалённых агентов Hermes). Проверено: `http://192.168.131.207:8801/v1` с AI-NAS.
- Hermes: `local_runtime.enabled=false` (встроенный llama-server :18434 отключён), `model.provider=local-autorouter`, `model.default=auto`, `model.base_url=http://127.0.0.1:8801/v1`, `api_mode=chat_completions`. Проверено: `hermes -z` → «Париж».
- Новый плагин `hermes-plugin-autostart/` (`local-autorouter`): автозапуск AutoRouter при старте Hermes + инструмент `autorouter_status` + хук `on_session_start`.
- Бенчмарки llama.cpp на M5: Qwen4-35B baseline (draft-mtp 2) — prompt 553 tps, gen 43–47 tps; Qwen3.8-27B — draft 3 лучше (13.6/11.3 vs 12.6/8.8); LFM2.5-24B — 73.5/65.2 tps (MTP не поддерживает); Agent-Venus — draft 2 лучше. В llama-swap добавлен `ttl: 300` (выгрузка простаивающих моделей, экономия RAM).

## 1.0.0 — 2026-12-31
- Local AutoRouter on Blood 0.0.28: `/v1/models`, `/v1/chat/completions` (stream/non-stream), `/health`, `/api/status`.
- Manual model selection + `auto` mode: 11 tiers (vision, creative_uncensored, hard, math, creative, code, agent, large, complex, simple, long), per-tier `reasoning_effort`.
- Config `config/autorouter.json`: 11 local models (llama-swap :8800 + Fermion :8000).
- Hermes integration without core changes: config provider `local-autorouter`; optional model-provider plugin.
- Deploy script `scripts/deploy-autorouter-mac.sh` (Blood install, build, config, LaunchDaemon :8801, Hermes provider, smoke test).
- Creative engines/models install script `scripts/install-creative-mac.sh`.
- Verified on AI-NAS: `blood check` ok, 8/8 tests, mock upstream (auto creative → m2 + effort medium; manual → m1; SSE streaming).
# Changelog

## 2027-01-01 — Hermes: уровни reasoning в пикере по chat-template каждой модели

- Причина: для sideloaded GGUF Hermes не имеет записи в каталоге → в пикере (`/api/model/options` → `capabilities.reasoning_efforts`) показывалась полная лестница, включая уровни, которые шаблон отклоняет (400 `reasoning_effort "max" is not supported`).
- Добавлены `hermes-plugin-reasoning-efforts/` (подменяет в памяти `explicit_route_efforts` для `llamacpp`; ядро не правится), `scripts/sync-reasoning-efforts.py` (chat-template → `local-reasoning-efforts.json` + `model_overrides.llamacpp.<model>.supports_reasoning: false` для шаблонов без `reasoning_effort`) и LaunchAgent `ru.x1o.hermes-reasoning-efforts` (раз в 5 минут, fingerprint — повторный прогон 0.4 с).
- Проверено на MacBook: плагин enabled, лог шлюза `active for 8 local models`, payload с `reasoning_efforts` у всех локальных моделей, `hermes -z` и `-m muse-glimmer-30b-uncensored --reasoning low` работают.
- Попытка объявить уровни через `providers.llamacpp` (config) отклонена: подменяет managed-провайдер, статический base_url ломается при fallback на ephemeral-порт, ключ из `key_env` не в env шлюза → откат.
