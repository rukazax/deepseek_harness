# Changelog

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
