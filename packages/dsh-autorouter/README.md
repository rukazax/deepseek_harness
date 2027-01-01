# dsh-autorouter — экономичный AutoRouter для DeepSeek Harness

Виртуальный провайдер `autorouter` с моделью `auto` (в пикере — **«⍟AutoRouter»**): под каждый запрос выбирает **самый дешёвый маршрут среди совместимых по качеству**, сохраняет кэш сессии и автоматически уходит на резерв при отказе. Ручной выбор любого провайдера/модели в пикере сохраняется.

## Маршруты (01.01.2027, v1.2.6 — реальные цены)

| Задача | Маршрут | Почему (по реальным ценам) |
|---|---|---|
| simple / complex (короткий/средний ввод) | **самый дешёвый из двух Flash-маршрутов**: offpeak — **DeepSeek Flash @ official API**; peak — **Flash @ Polza (scx-ai-gp)** | official offpeak `12,48 / 0,25 / 49,91 ₽` дешевле Polza/scx `12,82 / 0,32 / 51,29 ₽`; в peak official ×2 — дешевле Polza |
| large (длинная/параллельная сессия) | **DeepSeek V4.1 Flash @ official API** (`12,48 / 0,25 / 49,91 ₽` offpeak; peak ×2) | 98%+ cache-read: официальный cache-hit `0,25 ₽` дешевле Polza/scx `0,32 ₽` |
| hard (докажи/выведи формулу/глубокий анализ/очень длинный) | **DeepSeek V4 Pro @ official API** | качество для тяжёлых задач; не для рутины |
| image | **DeepSeek Flash @ official API** (при 402 — Polza Flash, `vision: true`) | vision; V4 Pro картинки не поддерживает |
| purpose (заголовки/компакция/служебные) | **Flash @ Polza (scx-ai-gp)**, low, без sticky-состояния | direct Polza; scx-ai-gp совместим с `off/low/medium/high` (см. ниже) |

**Рассуждение (01.01.2027, v1.2.6):** уровень выбирается вручную в пикере: **`off` / `low` / `medium` / `high` / `max`**; по умолчанию — `low`. В модели AutoRouter объявлены все пять уровней (`defaultEffort: low`); в логе `ROUTE ... effort=high routeEffort=high` видно, что ушло провайдеру. Маппинг: official DeepSeek не имеет `medium` → получает `low`; Polza-подпровайдер `scx-ai-gp` не объявляет `max` → для Polza `max` идёт как `high` (иначе polza-плагин отклонил бы запрос). Явный `reasoningEffort` из сессии/пикера имеет приоритет над конфигом `efforts` (по tier/purpose).

Маршрут выбирается по оценке стоимости текущего запроса + горизонта сессии (prompt-токены, ожидаемый output, cache-share, peak/offpeak). Если сессия уже шла через Polza, смена провайдера допускается только при выигрыше больше `switchMargin` (по умолчанию 15%) — чтобы не терять кэш. При отказе (AUTH/QUOTA/POLZA_AUTH/POLZA_QUOTA/POLZA_PAYMENT_REQUIRED/429/5xx/сеть/таймаут/TRANSPORT/STREAM_CLOSED/PI_AI_ERROR/context/пустой ответ) — резервная цепочка: Flash Polza ↔ official Flash; для hard — V4 Pro → official Flash → Polza Flash. Провайдер, давший сбой, получает cooldown 120 с и исключается из следующих запросов до его истечения. Если сбой случился уже после начала ответа, частичный текст не дублируется, но провайдер также уходит в cooldown — следующий запрос сразу идёт на резерв (`FAIL-AFTER-CONTENT` в логе). После успешного перехода на резерв в подсказке модели (badge в пикере) показывается цепочка `сбойный → резервный`.

### Реальная стоимость Polza (v1.2.6)

- **Откуда берётся реальная цена.** `scripts/sync-polza-price.mjs` запрашивает живой каталог `GET https://polza.ai/api/v1/models/deepseek/deepseek-v4.1-flash-1214`, берёт `providers[].pricing` в RUB/M (prompt / cache-read / completion) и пишет в `/etc/x1o/model-prices.json` (`rub_models["polza/deepseek/deepseek-v4.1-flash-1214"]` + `polza{provider,top_provider,efforts,pin,pinned,fetched_at,candidates}`). AutoRouter читает файл на каждом запросе; обновление — `x1o-autorouter-prices.timer` каждые 30 мин, без перезагрузки.
- **Автоматический выбор самого дешёвого подпровайдера Polza.** Уровни считаются ровно как в polza-плагине: `reasoning.mandatory === true` — единственный признак обязательности; `reasoning_toggle=ignored/rejected` не делает `off` недоступным. Самый дешёвый совместимый с `off+low+medium+high` — **`scx-ai-gp`** (`12,82 / 0,32 / 51,29 ₽`); `reka` (`19,23 / 0,38 / 76,94 ₽`) — резерв. AutoRouter сам выставляет `modelProviders["deepseek/deepseek-v4.1-flash-1214"]` в `/root/.dsh/polza/settings.json` через HTTP API Polza-плагина (`POST /api/polza/model-providers`, список `polza.pin`: scx-ai-gp первым, далее остальные совместимые по цене) при старте/смене прайса. Лог: `POLZA-PIN ... providers=scx-ai-gp,reka,...`. Live 01.01.2027: `provider=scx-ai-gp`, `cost_rub` совпал с прайсом scx; off/low/medium/high и `none` принимаются.
- **Почему раньше был `reka`.** До 01.01.2027 sync-скрипт считал `reasoning_toggle=ignored` признаком обязательного reasoning и отсеивал scx-ai-gp; это расходилось с polza-плагином (там mandatory только `reasoning.mandatory === true`) и с живым API (scx-ai-gp принимает `none`). В 1.2.6 логика выровнена; pin обновляется автоматически.
- **Фактическая стоимость.** Подтверждено live (session-81a47e33, 23.12.2026): Polza возвращает `usage.cost_rub` (и `usage.cost`) в ответе `/api/v1/chat/completions`; в стриме — в последнем чанке при `stream_options.include_usage`. Каталог `/api/v1/models` даёт только минимальную «от» цену (`top_provider.pricing`), не гарантию по конкретному запросу. Адаптер DSH сейчас прокидывает в `usage` только токены, поэтому AutoRouter: (а) считает и логирует стоимость по реальному прайсу выбранного/закреплённого провайдера (`USAGE ... cost≈…₽`), (б) если в `usage` появится `cost_rub`/`cost` — использует его как фактическую (`(reported)`). Сверка факта: `mcp__polza-ai__list_generations` → `costRub`; пример 23.12.2026: 46251 prompt + 3 completion → `0.56446041 ₽` при цене scx-ai-gp (совпало с оценкой `0.5645 ₽`); 145 + 7 → `0.00316619 ₽` при цене reka (совпало с `18,30168 / 73,20672 ₽`).
- **Официальный DeepSeek.** Цены — из `/etc/x1o/model-prices.json` (`models[...]` в USD × `usdRub` 83,2114; offpeak = половина peak; peak 01–04/06–10 UTC Пн–Пт); при изменении цен обновляйте `models` вручную/по документу DeepSeek.
- Полный каталог Polza не опрашивается в рантайме — AutoRouter использует только проверенные маршруты DeepSeek и синхронизированный прайс Flash.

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
    efforts: { simple: low, complex: low, large: low, hard: low, purpose: low }
```

Можно переопределить `pools`, `hardMarkers`, `complexMarkers`, `parallelMarkers`, `routes`, `failoverCodes`, `cooldownMs`. Пулы — только проверенные маршруты DeepSeek; дешёвые модели (Qwen4, GPT-6 Luna, GLM-5.3-Flash) остаются доступны вручную и могут быть добавлены в пулы после A/B по качеству.

**Failover (1.2.5, 28.12.2026).** `INVALID_REQUEST` добавлен в `failoverCodes`: если Polza отвечает `400` на крупном prompt, запрос уходит на резервный `flash-official`, а Polza получает cooldown 120 с. Проверка — `test-failover.mjs`, сценарий 5.

**Ручной уровень и дешёвый Polza-подпровайдер (1.2.6, 01.01.2027).** В пикере AutoRouter доступны `off/low/medium/high/max`; `defaultEffort: low`. `ensurePolzaPin` выставляет `modelProviders` Polza по `polza.pin` из `/etc/x1o/model-prices.json` (cheapest first). Проверка: `npm test` (reasoning 9 сценариев, prices 4), в логе `POLZA-PIN`, `ROUTE ... effort=high routeEffort=high`, `USAGE ... cost≈…₽` совпадает с ценой scx-ai-gp.

## Проверка

```bash
cd /root/deepseek_harness/packages/dsh-autorouter && npm test   # router + failover + reasoning + price sync
node scripts/sync-polza-price.mjs                                # dry-run: показать актуальный прайс Polza
node scripts/sync-polza-price.mjs --write                        # обновить /etc/x1o/model-prices.json
systemctl start x1o-autorouter-prices.service                    # ручной sync (таймер — каждые 30 мин)
tail -30 /var/log/dsh-autorouter.log                             # ROUTE / USAGE (cost≈…) / FAILOVER
```

Пикер: поле ввода → «Модель» → **AutoRouter** → **⍟AutoRouter**; в каталоге `/models/catalog` default должен быть `autorouter/auto`, а группы DeepSeek/Polza/Z.ai/Web — на месте.

## Ограничения

- Оценка стоимости — по реальному прайсу провайдера и токенам (prompt-токены по символам/3,5, ожидаемый output, cache-share 98,5%); фактический `usage.cost_rub` в DSH-адаптер не прокидывается, поэтому точная сверка — через Polza MCP `list_generations.costRub`/кабинет. Оценка и факт совпадают в пределах округления, пока провайдер и его прайс не менялись.
- Провайдеры Polza для Flash: `modelProviders` автоматически = `["scx-ai-gp", "reka", ...]` (cheapest first, совместимые с `off/low/medium/high`); `scx-ai-gp` выбран как самый дешёвый. `scx-ai-gp` не объявляет `minimal`/`xhigh`/`max`, поэтому AutoRouter для Polza маппит `max → high`. С 01.01.2027 x1o-патч polza-плагина (`/root/x1o/polza-filter-patch.py`) отбрасывает несовместимых провайдеров под запрошенный уровень (порядок cheapest-first сохраняется), поэтому прямой выбор `minimal`/`xhigh`/`max` у polza-модели в пикере работает: запрос уйдёт к совместимому провайдеру (`reka` и др.). Старые `relace/prime` и `inferact-vllm/openrouter` отсутствуют в каталоге Polza. При сбоях AutoRouter уходит на official.
- AutoRouter не заменяет ручной выбор: для Opus/Gemini/Claude или конкретной модели выберите её в пикере как раньше.
- V4 Pro для hard — компромисс «качество/цена»; при желании жёстче ограничить hard-маркеры в конфиге.

## Файлы

- `index.js` — адаптер провайдера, стрим, failover, состояние сессий, цены.
- `scripts/sync-polza-price.mjs` — синхронизация реального прайса Polza (`providers[].pricing`, off+low+medium+high совместимость, `pin` cheapest first).
- `lib/router.js` — чистая логика: классификация, оценка токенов, выбор маршрута, peak/offpeak.
- `test-router.mjs` — 12 проверок; `test-failover.mjs` — 5 сценариев (включая `INVALID_REQUEST`); `test-reasoning.mjs` — 9 сценариев (метаданные 5 уровней, ручной high/medium/max/off, failover low→low); `test-prices.mjs` — 4 сценария (scx-ai-gp cheapest, pin, RUB/M).
