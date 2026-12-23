# dsh-autorouter — экономичный AutoRouter для DeepSeek Harness

Виртуальный провайдер `autorouter` с моделью `auto` (в пикере — **«AutoRouter⍟»**): под каждый запрос выбирает **самый дешёвый маршрут среди совместимых по качеству**, сохраняет кэш сессии и автоматически уходит на резерв при отказе. Ручной выбор любого провайдера/модели в пикере сохраняется.

## Маршруты (22.12.2026)

| Задача | Маршрут | Почему |
|---|---|---|
| simple / complex (короткий/средний ввод) | **DeepSeek V4.1 Flash @ Polza** (совместимый провайдер выбирается автоматически) | при холодном кэше дешевле официального; тот же модель/качество |
| large (длинная/параллельная сессия) | **DeepSeek V4.1 Flash @ official API** (`12,48 / 0,25 / 49,91 ₽` offpeak; peak ×2) | 98%+ cache-read: официальный cache-hit в 3–7× дешевле |
| hard (докажи/выведи формулу/глубокий анализ/очень длинный) | **DeepSeek V4 Pro @ official API** | качество для тяжёлых задач; не для рутины |
| image | **DeepSeek Flash @ official API** | vision; V4 Pro картинки не поддерживает |
| purpose (заголовки/компакция/служебные) | **Flash @ Polza**, medium, без sticky-состояния | uncached-вызовы дешевле |

**Рассуждение (23.12.2026):** все маршруты AutoRouter работают со **средним уровнем** — `medium`. У Polza `medium` есть напрямую; у official DeepSeek шкала `off/low/high/max` без `medium`, поэтому по указанию владельца туда передаётся **`low`** (при этом у самого official DeepSeek в профиле default reasoningEffort тоже `low`). В модели AutoRouter в пикере отображается один уровень **«Средний»** (`defaultEffort: medium`); в логе `ROUTE ... effort=medium routeEffort=medium|low` видно, что реально ушло провайдеру. Явный `reasoningEffort` снаружи игнорируется — AutoRouter всегда приводит уровень к среднему.

Маршрут выбирается по оценке стоимости текущего запроса + горизонта сессии (prompt-токены, ожидаемый output, cache-share, peak/offpeak). Если сессия уже шла через Polza, смена провайдера допускается только при выигрыше больше `switchMargin` (по умолчанию 15%) — чтобы не терять кэш. При отказе (AUTH/QUOTA/POLZA_AUTH/POLZA_QUOTA/POLZA_PAYMENT_REQUIRED/429/5xx/сеть/таймаут/TRANSPORT/STREAM_CLOSED/PI_AI_ERROR/context/пустой ответ) — резервная цепочка: Flash Polza ↔ official Flash; для hard — V4 Pro → official Flash → Polza Flash. Провайдер, давший сбой, получает cooldown 120 с и исключается из следующих запросов до его истечения. Если сбой случился уже после начала ответа, частичный текст не дублируется, но провайдер также уходит в cooldown — следующий запрос сразу идёт на резерв (`FAIL-AFTER-CONTENT` в логе). После успешного перехода на резерв в подсказке модели (badge в пикере) показывается цепочка `сбойный → резервный`.

Цены читаются из `/etc/x1o/model-prices.json` (при отсутствии — встроенные значения); курс `usdRub` — параметр конфигурации (по умолчанию 83,2114). Полный каталог Polza не опрашивается в рантайме — AutoRouter использует только проверенные маршруты DeepSeek.

## Установка в профиль

```bash
# package.json профиля: dsh-autorouter: link:/root/deepseek_harness/packages/dsh-autorouter
# bundles: добавить "dsh-autorouter"
# cordis.patch.yml профиля:
# - id: agent-default-model
#   name: "@deepseek-ai/dsh-agent-default-model"
#   config: { provider: autorouter, model: auto }
```

Провайдер и модель по умолчанию — `autorouter/auto`; в пикере остаются DeepSeek API, Polza, Z.ai, Веб-версия DeepSeek для ручного выбора.

## Конфигурация

```yaml
- id: dsh-autorouter
  config:
    log: /var/log/dsh-autorouter.log
    stateFile: /var/lib/dsh-autorouter/state.json
    priceFile: /etc/x1o/model-prices.json
    usdRub: 83.2114
    switchMargin: 0.15
    steadyCacheShare: 0.985
    futureCalls: { simple: 1, complex: 3, large: 10, hard: 3 }
    outputTokens: { simple: 600, complex: 1200, large: 2000, hard: 2500 }
    efforts: { simple: medium, complex: medium, large: medium, hard: medium, purpose: medium }
```

Можно переопределить `pools`, `hardMarkers`, `complexMarkers`, `parallelMarkers`, `routes`, `failoverCodes`, `cooldownMs`. Пулы — только проверенные маршруты DeepSeek; дешёвые модели (Qwen4, GPT-6 Luna, GLM-5.3-Flash) остаются доступны вручную и могут быть добавлены в пулы после A/B по качеству.

## Проверка

```bash
cd /root/deepseek_harness/packages/dsh-autorouter && node test-router.mjs && node test-failover.mjs && node test-reasoning.mjs
tail -30 /var/log/dsh-autorouter.log     # ROUTE / USAGE / FAILOVER
```

Пикер: поле ввода → «Модель» → **AutoRouter** → **AutoRouter⍟**; в каталоге `/models/catalog` default должен быть `autorouter/auto`, а группы DeepSeek/Polza/Z.ai/Web — на месте.

## Ограничения

- Это эвристическая оценка стоимости (prompt-токены по символам/3,5, ожидаемый output, cache-share 98,5%), а не биллинг; фактический расход — в счётчиках провайдеров.
- Провайдеры Polza для Flash: с 23.12.2026 `modelProviders` пуст — плагин сам выбирает совместимых провайдеров под запрошенный effort (старые `relace/prime` и `inferact-vllm/openrouter` отсутствуют в актуальном каталоге Polza). Качество/латентность могут отличаться от прямого DeepSeek; при сбоях AutoRouter уходит на official.
- AutoRouter не заменяет ручной выбор: для Opus/Gemini/Claude или конкретной модели выберите её в пикере как раньше.
- V4 Pro для hard — компромисс «качество/цена»; при желании жёстче ограничить hard-маркеры в конфиге.

## Файлы

- `index.js` — адаптер провайдера, стрим, failover, состояние сессий, цены.
- `lib/router.js` — чистая логика: классификация, оценка токенов, выбор маршрута, peak/offpeak.
- `test-router.mjs` — 12 проверок; `test-failover.mjs` — 4 сценария; `test-reasoning.mjs` — 4 сценария (medium для Polza, low для official, маппинг при failover).
