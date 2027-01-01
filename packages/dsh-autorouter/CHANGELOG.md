# Changelog

## 1.2.6 — 2027-01-01

- **Ручной выбор уровня рассуждения.** Модель `autorouter/auto` объявляет в пикере `off/low/medium/high/max` (`defaultEffort: low`); `options.reasoningEffort` из сессии/пикера имеет приоритет над `cfg.efforts` (по tier/purpose). Маппинг: official DeepSeek `medium → low` (у official нет medium); Polza `max → high` (самый дешёвый подпровайдер scx-ai-gp не объявляет max). Лог `ROUTE ... effort=... routeEffort=...`.
- **Автоматический выбор самого дешёвого Polza-подпровайдера.** `scripts/sync-polza-price.mjs` считает уровни ровно как polza-плагин (`reasoning.mandatory === true`, без оглядки на `reasoning_toggle=ignored/rejected`) и пишет `polza.provider = scx-ai-gp`, `polza.pin = [scx-ai-gp, reka, ...]` (cheapest first) в `/etc/x1o/model-prices.json`. AutoRouter через HTTP API Polza-плагина (`POST /api/polza/model-providers`) выставляет `modelProviders` модели на этот список при старте/смене прайса; лог `POLZA-PIN`. Живой тест 01.01.2027: `provider=scx-ai-gp`, `cost_rub` совпал с прайсом scx; `off/low/medium/high` и `none` принимаются.
- **Тесты:** `test-reasoning.mjs` — 9 сценариев (метаданные 5 уровней, ручной high/medium/max/off); `test-prices.mjs` — 4 сценария (scx-ai-gp cheapest, pin, RUB/M); `test-router`/`test-failover` без изменений. Версия 1.2.6.

## 1.2.5 — 2026-12-28

- **`INVALID_REQUEST` добавлен в `failoverCodes`.** 28.12.2026 Polza отклонила первый запрос двух служебных сессий (`Ежедневный разбор ошибок портала` и `Ежедневный разбор DSH/AI-NAS`) с `400 INVALID_REQUEST: Запрос отклонён. Проверьте параметры модели…`; AutoRouter не считал код переключаемым и писал `FAIL … (запасного хода нет)`. Теперь при таком отказе запрос уходит на резервный маршрут (`flash-official`), а провайдер получает cooldown. Тест: `test-failover.mjs`, сценарий 5.

## 1.2.4 — 2026-12-23

- Метка модели `autorouter/auto` переименована: **«AutoRouter⍟» → «⍟AutoRouter»** (символ ⍟ U+235F перед названием; в пикере и `/models/catalog` — `⍟AutoRouter`). Логика маршрутов/цен не менялась; тесты и README обновлены; версия 1.2.4.

## 1.2.3 — 2026-12-23

- **Реальная стоимость в расчёте маршрута.** Polza-прайс Flash в `/etc/x1o/model-prices.json` теперь берётся из живого каталога Polza (`/api/v1/models/...` → `providers[].pricing` в RUB/M), а не из устаревшего снимка каталога (`2,46 / 1,72 / 12,31 ₽`). Добавлен `scripts/sync-polza-price.mjs` (+ `test-prices.mjs`): выбирает совместимого с `low` и `off` провайдера, пишет `rub_models` и метаданные `polza{provider,top_provider,fetched_at,candidates}`; таймер `x1o-autorouter-prices.timer` обновляет файл каждые 30 мин без перезагрузки AutoRouter.
- **Провайдер Polza = `reka`** (`18,30 / 0,37 / 73,21 ₽`): единственный в каталоге, кто умеет и `low`, и `off` (`reasoning_toggle=supported`); `scx-ai-gp` (`12,20 / 0,31 / 48,80 ₽`) дешевле, но `reasoning_toggle=ignored` → polza-плагин считает reasoning обязательным и `off` (заголовки/компакция) с ним недоступен. В `/root/.dsh/polza/settings.json` закреплено `modelProviders["deepseek/deepseek-v4.1-flash-1214"]=["reka"]`; auto-выбор Polza для `low` и так давал reka (подтверждено `usage.cost_rub`). Заголовки/компакция с `off` снова работают (проверено: title provider polza).
- **Маршрутизация по реальным ценам:** offpeak simple/complex теперь выбирают **official Flash** (`12,48 / 0,25 / 49,91 ₽`) вместо Polza (`18,30 / 0,37 / 73,21 ₽`); в peak (official ×2) — Polza; large — official cache-hit; hard — V4 Pro; image — official. Логика выбора не менялась — изменились только реальные цены; тесты `test-router.mjs` обновлены (offpeak official / peak Polza; sticky — в peak).
- **`USAGE` логирует стоимость:** `cost≈…₽` по реальному прайсу маршрута/фактическим токенам; если провайдер вернёт `usage.cost_rub`/`usage.cost`, используется он (`(reported)`); в состояние сессии пишутся `lastCostRub`, `lastCostSource`, `totalCostRub`. (DSH-адаптер Polza пока прокидывает только токены; фактическая сверка — через Polza MCP `list_generations.costRub`.)
- Метка Polza-маршрута — `DeepSeek Flash @ Polza (reka)`; `priceDefaults.polzaFlash` обновлены под реальный прайс; версия 1.2.3.
- **LightRAG:** `/etc/lightrag.env` — `LIGHTRAG_LLM_PROVIDER=scx-ai-gp,inference-net`; после восстановления POLZA_API_KEY в `/run/x1o/secrets.env` (KeePass) primary снова работает: в `/var/log/lightrag-llm.log` `provider=primary ok=true`, HTTP 503 нет. Заголовки/компакция DSH — direct Polza с `off` через reka.

## 1.2.2 — 2026-12-23

- Все маршруты AutoRouter переведены на **низкий уровень рассуждения** (`low`): `DEFAULTS.efforts` = `low` для simple/complex/large/hard/purpose; `effortFor` по умолчанию возвращает `low`. Official DeepSeek и Polza получают `low`; в логе `ROUTE` — `effort=low routeEffort=low`.
- Модель AutoRouter объявляет reasoning `{efforts:[low «Низкий»], defaultEffort: low}`; в пикере отображается «Низкий».
- Тесты `test-reasoning.mjs`/README/CHANGELOG обновлены; версия 1.2.2.
- В профиле модель по умолчанию — **`autorouter/auto`** (`agent-default-model`), в конфиге `dsh-autorouter` явно заданы `efforts: low`.
- LightRAG (отдельный `/etc/lightrag.env`): устранены недействительные провайдеры `relace/prime`/`inferact-vllm/openrouter` → `scx-ai-gp,inference-net` (оба поддержаны каталогом Polza и умеют `reasoning: none`); primary 503 прекращён.

## 1.2.1 — 2026-12-23

- Метка модели: **«AutoRouter⍟»** (убрано «бюджет»; было «AutoRouter⍟ бюджет»).
- Official DeepSeek: маппинг `medium → low` (вместо `high`) — по указанию владельца; в `ROUTE`/`FAILOVER` теперь `routeEffort=low`. У самого official DeepSeek в профиле `llm-deepseek.reasoningEffort: low`.
- Тесты `test-reasoning.mjs`/`test-failover.mjs`/README обновлены под метку и official `low`.
- Исправлен `PI_AI_ERROR` на Polza: в `/root/.dsh/polza/settings.json` убран недействительный пиннинг `relace/prime`/`inferact-vllm/openrouter` (`modelProviders: {}`), плагин выбирает совместимых провайдеров под effort; это же устранило ошибку компакции «Уровень рассуждений off недоступен…».

## 1.2.0 — 2026-12-23

- Все используемые модели AutoRouter переведены на **средний уровень рассуждения**: `DEFAULTS.efforts` = `medium` для simple/complex/large/hard/purpose; `effortFor` больше не зависит от tier.
- Маппинг под провайдера: Polza (`deepseek/deepseek-v4.1-flash-1214`) получает `reasoningEffort: medium`; official DeepSeek (`deepseek-flash`, `deepseek-v4-pro`) — `high` (у official шкала `off/low/high/max`, `medium` отсутствует; `high` — средний/default). В логе `ROUTE` добавлено `routeEffort=...`.
- Модель AutoRouter объявляет reasoning-метаданные: один уровень `medium` с именем **«Средний»**, `defaultEffort: medium`; в пикере видно «Средний».
- Метка модели переименована: **«AutoRouter - бюджет» → «AutoRouter⍟ бюджет»** (символ ⍟ U+235F; в запросе между ⍟ и «бюджет» был перенос строки, в названии — пробел).
- Тесты: добавлен `test-reasoning.mjs` (4 сценария: метаданные/лейбл, Polza medium, official hard→high, failover Polza→official); `test-failover.mjs` обновлён под новую метку.

## 1.1.1 — 2026-12-22

- Сбой после начала ответа (`FAIL-AFTER-CONTENT`): частичный текст не дублируется, но провайдер получает cooldown 120 с — следующий запрос сразу уходит на резерв. Это закрывает случай, когда `TRANSPORT` пришёл на финальном чанке уже после выданного ответа.
- `dsh-llm-failover` 0.1.2: пропуск внешнего failover теперь определяется и по активному выбору агента (`agent.model.current()`), а не только по `provider` события — событие может прийти с внутреннего `deepseek-official`/`polza`, хотя сессия остаётся на `autorouter/auto`. Расширен `test-failover.mjs` (4 сценария); в `dsh-llm-failover` добавлен `test-skip.mjs`.

## 1.1.0 — 2026-12-22

- Пикер: метка модели `autorouter/auto` переименована **«AutoRouter · авто» → «AutoRouter - бюджет»**; описание модели отражает бюджет-маршрут и failover.
- Автопереключение провайдера при недоступности/сбое текущего: в `failoverCodes` добавлены `TRANSPORT`, `STREAM_CLOSED`, `DISCOVERY_FAILED`, `DISCOVERY_UNSUPPORTED`, `INVALID_RESPONSE`, а также коды Polza (`POLZA_AUTH`, `POLZA_QUOTA`, `POLZA_ACCOUNT_QUOTA`, `POLZA_ACCOUNT_SIGN_IN_REQUIRED`, `POLZA_PAYMENT_REQUIRED`, `PAYMENT_REQUIRED`, `INSUFFICIENT_BALANCE`), `PI_AI_ERROR`, `UNKNOWN`, `HTTP_402` — иначе сбой Polza с префиксом `POLZA_*` не считался переключаемым. До первого содержательного чанка цепочка `fallbackChain` (Flash Polza ↔ official Flash; hard — V4 Pro → official Flash → Polza Flash); провайдер после сбоя получает cooldown 120 с и исключается из маршрутов до истечения — запрос сразу идёт на другого провайдера.
- Подсказка в пикере (badge списка моделей и resolveModel): после успешного перехода показывается цепочка `flash-polza → flash-official` (тон warning); обновляется через `llm/adapters-updated`, без рестарта DSH.
- История маршрутизации сохраняет routeId выбранного/резервного маршрута в `/var/lib/dsh-autorouter/state.json`; pricing и sticky-кэш — как в 1.0.0.
- Тесты: `node test-router.mjs` — 12 проверок; отдельный failover-тест (фейковый `ctx.llm.stream`): отказ Polza по `TRANSPORT` → ответ от `deepseek-official/deepseek-flash`; следующая сессия в cooldown сразу идёт мимо Polza.

## 1.0.0 — 2026-12-22

- Новый экономичный AutoRouter вместо удалённых `autorouter` 0.3.3 и `autorouter-polza`:
  - маршруты DeepSeek Flash @ Polza `relace/prime` (uncached/короткие/служебные) и official DeepSeek Flash (длинные cache-heavy), V4 Pro для hard, official Flash для image;
  - оценка стоимости по `/etc/x1o/model-prices.json`, peak/offpeak, prompt-токенам, output и cache-share;
  - sticky-маршрут сессии и hysteresis 15% для сохранения кэша; состояние `/var/lib/dsh-autorouter/state.json`;
  - failover Flash Polza ↔ official Flash; hard: V4 Pro → official Flash → Polza Flash; cooldown 120 с;
  - журнал `/var/log/dsh-autorouter.log` (ROUTE/USAGE/FAILOVER), ротация 4 МБ;
  - `autorouter/auto` — модель по умолчанию для новых сессий; ручной выбор провайдеров/моделей сохранён.
- Тесты: `node test-router.mjs` — 11 проверок.
