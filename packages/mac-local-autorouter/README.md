# mac-local-autorouter — локальный AutoRouter для MacBook Air M5 (Blood)

> **Статус (01.01.2027):** Все 9 GGUF-моделей физически лежат в `~/.hermes/models/` (стандартный путь Local Hermes); `~/.hermes/models/` содержит всё: 13 GGUF-файлов LLM, `creative/` (ComfyUI/ACE-Step) и `draft/` (Fermion/Neutrino-2); сервисы читают их через ACL для `ai-nas`.  AutoRouter удалён с MacBook Air M5 — модели перенесены в штатный Local Hermes (llama.cpp b13875, 9 GGUF-моделей), Neutrino-2 остаётся отдельным провайдером `fermion`. Исходники и документация сохранены в этом пакете; публикация в отдельный открытый GitHub-репозиторий отложена по решению владельца (нужно право `repository_creation=write` или ручное создание репозитория).


OpenAI-совместимый агрегатор локальных LLM на MacBook Air M5 32 ГБ: `llama-swap` (:8800, 10 моделей) + `Fermion` (:8000, neutrino-2) + будущие движки. Написан на **Blood 0.0.28** (anomalyco/blood, MIT, pre-alpha), встраивается в **Hermes** без правки ядра (провайдер `local-autorouter` в `config.yaml`; опционально — model-provider plugin).

## Схема работы

![AutoRouter — схема работы](assets/architecture.png)

```mermaid
flowchart LR
    H[Hermes Agent<br/>provider local-autorouter] -->|HTTP| A
    R[Удалённые агенты<br/>LAN / OpenAI-совместимые] -->|HTTP| A
    C[CLI / скрипты] -->|HTTP| A
    A[AutoRouter :8801<br/>Blood 0.0.28 · 1.98 МБ · 3.4 МБ RSS] -->|upstream| S[llama-swap :8800<br/>Go · 46.9 МБ · ttl 300 c]
    A -->|upstream| F[Fermion :8000<br/>Python · Neutrino-2]
    S -->|loads| L[llama.cpp<br/>10 GGUF-моделей]
    F -->|serves| N[Neutrino-2<br/>4.8 ГБ]
    CFG[config/autorouter.json<br/>upstreams · models · routes · efforts · markers] -.->|читает| A
```

- `auto` → классификация tier → `routes[tier]` → первый известный upstream → `reasoning_effort = efforts[tier]`.
- Ручной выбор: `model` = id модели → её upstream, `reasoning_effort` клиента сохраняется.
- Стрим (SSE) проходит через `Outcome.Pipe`; non-stream — обычный JSON.

## Возможности

- `GET /v1/models` — `auto` + все локальные модели (`owned_by` = upstream).
- `POST /v1/chat/completions` — стрим и non-stream (SSE проходит через `Outcome.Pipe`).
- **Ручной выбор**: `model` = id модели → её upstream, `reasoning_effort` клиента сохраняется.
- **Auto**: `model` = `auto` → классификация tier → `routes[tier]` → первый известный → `reasoning_effort = efforts[tier]`.
- `GET /health` → `ok`, `GET /api/status` → счётчики.
- Конфиг: `~/LLM/configs/autorouter.json` (upstreams, 11 моделей, 11 tier'ов, efforts, markers, large_chars).

## Классификация (tier)

`vision` (image part) → `creative_uncensored` (маркер uncensored) → `hard` → `math` → `creative` → `code` → `agent` (маркер или `tools`) → `large` (>20000 символов) → `complex` → `simple`.

| Tier | Маршрут | Effort |
|---|---|---|
| simple | qwen4-35b-base → lfm2.5-24b → neutrino-2 | low |
| complex | qwen4-35b-base → agent-venus-35b → qwen3.8-27b-base | medium |
| large | inkling-2-mini → qwen4-35b-base | low |
| hard | qwen3.8-27b-base → agent-venus-35b → neutrino-2 | high |
| creative | muse-glimmer-30b-uncensored → qwen4-35b-uncensored → qwen3.8-27b-uncensored | medium |
| creative_uncensored | qwen4-35b-uncensored → muse-glimmer-30b-uncensored → qwen3.8-27b-uncensored | medium |
| code | qwen4-35b-base → inkling-2-mini → agent-venus-35b | medium |
| agent | agent-venus-35b → qwen4-35b-base | medium |
| math | neutrino-2 → qwen3.8-27b-base → qwen4-35b-base | high |
| vision | inkling-2-mini → qwen4-35b-base | low |
| long | inkling-2-mini | low |

## Установка на Mac

```bash
# 1. Blood (macOS 15+, Apple Silicon, Xcode CLT)
#    GitHub с Mac отдаёт ~20 КБ/с (144 МБ -> ~2 ч), поэтому архив ставится локально:
scp blood-0.0.28-macos-arm64.tar.gz blood-SHA256SUMS.txt blood-install.sh ai-nas@192.168.131.207:~/LLM/engines/
#    (или curl -fsSL https://blood-lang.org/install.sh | sh, если сеть быстрая)

# 2. Пакет на Mac (с AI-NAS)
scp -r autorouter-src ai-nas@192.168.131.207:~/LLM/engines/
scp config/autorouter.json ai-nas@192.168.131.207:~/LLM/engines/autorouter-src/

# 3. Сборка + LaunchDaemon + Hermes-провайдер
ssh ai-nas@192.168.131.207 'bash -s' < scripts/deploy-autorouter-mac.sh
```

`deploy-autorouter-mac.sh`: Blood из локального архива (`--archive/--checksums`) или curl, `blood pkg lock && blood check && blood test && blood build` → `~/LLM/engines/autorouter/autorouter`, конфиг `~/LLM/configs/autorouter.json`, LaunchDaemon `ru.x1o.autorouter.plist` (:8801, UserName ai-nas, KeepAlive, **NumberOfFiles 8192** — без лимита падает с `Too many open files`), провайдер Hermes `local-autorouter`, smoke-тест.

## Творческие движки (ComfyUI + ACE-Step)

```bash
# модели и движки на Mac (с AI-NAS)
rsync -av /srv/tank/LLM/MacBook-Air-M5-32GB/creative/ ai-nas@192.168.131.207:~/LLM/models/creative/
scp -r ComfyUI ai-nas@192.168.131.207:~/LLM/engines/
scp ACE-Step-1.5-mac.zip ai-nas@192.168.131.207:~/LLM/engines/
# установка + LaunchDaemons
ssh ai-nas@192.168.131.207 'bash -s' < scripts/setup-creative-mac.sh
```

`setup-creative-mac.sh`: распаковка ACE-Step, venv ComfyUI на `python_embeded` 3.11 (torch 2.10 MPS; `comfyui-workflow-templates` исключён — тянет ~1 ГБ media-колёс и необязателен), симлинки моделей в `ComfyUI/models/*` и `ACE-Step-1.5/checkpoints`, LaunchDaemons `ru.x1o.comfyui` (:8188) и `ru.x1o.acestep` (:8001, `PYTHONPATH` = корень проекта, `--lm-model-path acestep-5Hz-lm-1.7B` — иначе тянет 4B с HF на 44 КБ/с).

Проверено на MacBook (31.12.2026): ComfyUI 0.50.0 MPS — SDXL txt2img 1024×1024 за ~60 с; ACE-Step API (MLX, acestep-v15-turbo + 5Hz-lm-1.7B) — mp3 10 с, 200 OK.

## Hermes (без правки ядра, §61)

```yaml
providers:
  local-autorouter:
    api: http://127.0.0.1:8801/v1
    name: Local AutoRouter
    api_key: null
```

Опционально — нативный plugin: `hermes-plugin/` → `$HERMES_HOME/plugins/model-providers/local-autorouter/` (`LOCAL_AUTOROUTER_API_KEY=local` в env Hermes).

### Уровни reasoning в пикере (01.01.2027)

Пикер Hermes строит список уровней из `capabilities.reasoning_efforts`; для sideloaded GGUF встроенный каталог Hermes записи не имеет, поэтому показывалась полная лестница (`none…ultra`), включая уровни, которые chat-template отклоняет (`reasoning_effort "max" is not supported`). Решение без правки ядра (§61):

- `scripts/sync-reasoning-efforts.py` читает chat-template каждого staged GGUF (метаданные в первых 32–96 МБ), извлекает реально поддерживаемые `reasoning_effort` (`not in (...)` / `effort_map = {...}`), пишет `~/.hermes/local-reasoning-efforts.json`; для моделей без `reasoning_effort` в шаблоне ставит `model_overrides.llamacpp.<model>.supports_reasoning: false` (контрол скрыт). Без изменений файлов моделей повторный прогон ≈0.4 с (fingerprint в JSON).
- `hermes-plugin-reasoning-efforts/` → `~/.hermes/plugins/x1o-reasoning-efforts/`, включить `hermes plugins enable x1o-reasoning-efforts` — подменяет в памяти `agent.reasoning_effort.explicit_route_efforts` для провайдера `llamacpp` (шлюз подхватывает без рестарта).
- `scripts/ru.x1o.hermes-reasoning-efforts.plist` → `~/Library/LaunchAgents/` — синк раз в 5 минут; новые GGUF в `~/.hermes/models/` подхватываются автоматически.

| Модель | Уровни в пикере (01.01.2027) |
|---|---|
| agent-venus-35b, qwen4-35b-uncensored, Qwen4-35B-A3B-UD-IQ4_XS | none, low, high, xhigh |
| loyal-puli-30b, muse-glimmer-30b-uncensored | none, low, medium, high, xhigh |
| qwen3.8-27b-base, qwen3.8-27b-uncensored | none, low, medium, xhigh |
| inkling-2-mini | none, minimal, low, medium, high, xhigh, max |
| cyber-ornith-9b, lfm2.5-24b | шаблон не принимает `reasoning_effort` → контрол скрыт |

Проверено на MacBook: `hermes plugins list` — enabled; лог шлюза `x1o-reasoning-efforts: active for 8 local models`; payload `/api/model/options` с загруженными плагинами содержит `reasoning_efforts` у всех локальных моделей; `hermes -z` и `-m muse-glimmer-30b-uncensored --reasoning low` отвечают.

## Проверка

```bash
curl -s http://127.0.0.1:8801/health
curl -s http://127.0.0.1:8801/v1/models
curl -s http://127.0.0.1:8801/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"напиши рассказ про кота"}]}'
```

Проверено на AI-NAS (31.12.2026): `blood check` ok, 8/8 тестов (classify/choose/rewrite), mock upstream: auto creative → m2 + effort medium; manual → m1; streaming SSE → чанки + `[DONE]`.
Проверено на MacBook (31.12.2026): `/v1/models` = auto + 11 моделей; auto-чат → Qwen4-35B base; ручной выбор и streaming SSE работают; LaunchDaemon `ru.x1o.autorouter` :8801; провайдер `local-autorouter` в `config.yaml` Hermes.

## Бенчмарки и сравнение с аналогами (01.01.2027, MacBook Air M5 32 ГБ)

Замеры перед удалением AutoRouter: один и тот же запрос, модель `qwen3.8-27b-base`, 5 прогонов.

| Метрика | direct llama-server | llama-swap (Go) | **AutoRouter (Blood)** | Python-прокси (stdlib) |
|---|---:|---:|---:|---:|
| `/v1/models`, медиана | 0.2 мс | 0.3 мс | **0.2 мс** | 0.8 мс |
| TTFB (stream, max_tokens=1) | 377 мс | 367 мс | **349 мс** | — |
| RSS процесса | — | 31.9 МБ | **3.4 МБ** | 23.6 МБ |
| Размер бинаря | — | 46.9 МБ | **1.98 МБ** | — |
| Старт до `/health` | — | 0.46 с | **0.02 с** | ~1 с |

![AutoRouter vs аналоги](assets/benchmark.png)

**Вывод о Blood:** для небольших производительных сервисов (HTTP-прокси, роутеры, CLI) Blood даёт отличный результат — бинарь 2 МБ, 3.4 МБ RSS, старт 20 мс, накладные расходы в пределах шума (0–30 мс), сравним с Go и лучше Python по памяти/старту. Но экосистема незрелая (pre-alpha 0.0.28, мало библиотек/инструментов/сообщества, ограниченная отладка) — как основной язык для разработки программ применять не стоит; разумно точечно для узких высокопроизводительных компонентов.

## English

Local AutoRouter for MacBook Air M5 32 GB: an OpenAI-compatible aggregator of local LLMs (`llama-swap` :8800 + `Fermion` :8000) written in Blood 0.0.28, integrated into Hermes without core changes (config provider `local-autorouter`; optional model-provider plugin). Manual model selection or `auto` mode (task tier → route → reasoning effort). See `autorouter-src/main.blood`, `config/autorouter.json`, `scripts/deploy-autorouter-mac.sh`. The `x1o-reasoning-efforts` Hermes plugin + `scripts/sync-reasoning-efforts.py` expose per-model reasoning levels derived from each GGUF chat template in the picker (no core edits; `model_overrides` hides the control for templates without `reasoning_effort`).

## Ограничения

- MVP: health-check/cooldown/failover не реализованы (выбор первого известного кандидата); `sticky`/`switch_margin`/`cooldown_sec` в конфиге зарезервированы.
- Blood pre-alpha (0.0.28) — без обратной совместимости до 1.0; версия зафиксирована.
- Деплой на Mac выполнен 31.12.2026 (192.168.131.207); Draw Things не ставился (ручная установка из App Store/dmg).

## Удалённый доступ и нативная интеграция в Hermes (01.01.2027)

- **`--host`**: AutoRouter слушает IPv4 из флага (по умолчанию `127.0.0.1`). Для удалённых агентов Hermes:
  `--host 0.0.0.0` → `http://192.168.131.207:8801/v1` (проверено с AI-NAS).
- **Вместо встроенного local_runtime**: в `~/.hermes/config.yaml` (командами `hermes config set`):
  `local_runtime.enabled=false`, `model.provider=local-autorouter`, `model.default=auto`,
  `model.base_url=http://127.0.0.1:8801/v1`, `api_mode=chat_completions`.
  Встроенный llama-server :18434 больше не стартует; `hermes -z` идёт через AutoRouter.
- **Автозапуск при старте Hermes**: плагин `hermes-plugin-autostart/` (`local-autorouter`) —
  при загрузке Hermes проверяет `/health` и поднимает бинарь, если он не запущен; инструмент
  `autorouter_status`; хук `on_session_start`. Ядро Hermes не меняется (правило 61).
- **Скрипты**: `scripts/verify-mac-stack.sh` (проверка после ребута), `scripts/optimize-mac.sh`
  (трекеры/реклама/Touch ID/Spotlight), `scripts/bench-autorouter.sh` (latency/streaming/concurrency).
