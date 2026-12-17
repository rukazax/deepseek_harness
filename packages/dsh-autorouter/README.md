# dsh-autorouter 0.3.3

Виртуальный провайдер `autorouter` для DeepSeek Harness: выбирает ступень сложности запроса,
идёт по приоритетной цепочке моделей и бесшумно переключается на следующую при отказе.
A virtual `autorouter` provider for DSH: picks a complexity tier, walks an ordered model chain,
and fails over to the next entry on a switchable error.

## Как работает / How it works

Ступень сложности последнего пользовательского сообщения (служебный рантайм-контекст отсекается):

| Условие (первое совпадение) | Ступень | Старт (веб-канал) | Усилие |
|---|---|---|---|
| параллельная/пакетная задача | `large` | `deepseek-web/deepseek-reasoner` | max |
| длина > 40 000 символов | `large` | `deepseek-web/deepseek-reasoner` | max |
| длина ≥ 6 000 символов / маркер сложности / ≥ 3 блоков кода | `complex` | `deepseek-web/deepseek-reasoner` | high |
| всё остальное (и служебные `purpose`) | `simple` | `deepseek-web/deepseek-chat` | high |

При недоступности/отказе — **вниз по цепочке в порядке убывания приоритета**:

```
deepseek-chat high → deepseek-chat max → deepseek-reasoner high → deepseek-reasoner max
→ glm-5.3-flash low → glm-5.3-flash high → glm-5.3-flash max
→ deepseek-v4.1-flash low → deepseek-v4.1-flash high → deepseek-v4.1-flash max
```

Соответствие названий из окна чата DSH:

| В окне чата | Провайдер / модель DSH |
|---|---|
| deepseek-chat | `deepseek-web/deepseek-chat` |
| deepseek-reasoner | `deepseek-web/deepseek-reasoner` |
| GLM-5.3-Flash | `zai/glm-5.3-flash` |
| DeepSeek-V4.1-Flash | `deepseek-official/deepseek-flash` (id `deepseek-flash`) |

Старт выбирается по ступени; если модель ступени недоступна или дала переключаемую ошибку —
следующая запись цепочки (включая тот же провайдер с другим усилием, например chat high → chat max).
Служебные запросы (`purpose`, например заголовок сессии) идут как `simple`.

Режим веб-канала (`/var/lib/dsh-autorouter/mode.json`, читается на каждом запросе):

- `mode=web` — старт по таблице выше.
- `mode=api` (веб-канал не подтверждён вручную) — записи `deepseek-web` пропускаются,
  старт по ступени: simple → `zai/glm-5.3-flash@low`, complex → `zai/glm-5.3-flash@high`,
  large → `zai/glm-5.3-flash@max`, далее вниз по цепочке.
- `mode=api` пишется только при **переключаемом** отказе (AUTH/QUOTA/TIMEOUT/NO_ADAPTER/429/NETWORK…)
  модели `deepseek-web`; сбой `zai`/`deepseek-official` или не-переключаемая ошибка (HTTP 500 и т.п.)
  режим не меняет.
- После первого переключаемого отказа `deepseek-web` остальные веб-модели в этом же запросе
  пропускаются — запрос сразу идёт к первой не-веб записи цепочки.

Переключаемые коды (`failoverCodes`): `AUTH, INVALID_CREDENTIAL, QUOTA, ACCOUNT_QUOTA, TIMEOUT,
NO_ADAPTER, HTTP_401, HTTP_403, HTTP_429, NETWORK, RATE_LIMIT, CONTEXT_WINDOW_EXCEEDED, SERVER,
TRANSPORT, EMPTY_RESPONSE, HTTP_500, HTTP_502, HTTP_503, HTTP_504, PROVIDER_ERROR`. Неотключаемые
ошибки сразу отдаются клиенту. Глобальный `mode=api` включает подмножество `modeSwitchCodes` при
отказе `deepseek-web` (AUTH/QUOTA/TIMEOUT/NO_ADAPTER/401/403/429/NETWORK/RATE_LIMIT); переполнение
контекста и транзиентные сбои модели режим не меняют. При `CONTEXT_WINDOW_EXCEEDED` повторы той же
модели с другим усилием пропускаются.

**Смена аккаунта DeepSeek Web без прерывания задачи (0.3.3, 17.12.2026).** При отказе
`deepseek-web` с переключаемым кодом (AUTH, RATE_LIMIT, TRANSPORT, SERVER, `PROVIDER_ERROR` —
включая `40303 CHALLENGE_REQUIRED` и `RISK_DEVICE_DETECTED`, а также сетевые/HTTP-ошибки)
autorouter сначала вызывает helper `accountFailover.command`
(`/usr/local/sbin/x1o-deepseek-web-failover`): тот прямым HTTPS probe'ит аккаунты, выбирает
следующий живой (сначала второй основной, затем резерв), атомарно пишет `activeId` и гасит
транспорт старого профиля. Через `retryDelayMs` тот же запрос повторяется на новом аккаунте —
**в рамках текущего хода**, без ошибки пользователю. Если живого аккаунта нет, для канальных
кодов и `PROVIDER_ERROR` пишется `mode=api`, оставшиеся веб-модели пропускаются и запрос
продолжается на API-цепочке (`zai` → `deepseek-official`) — задача не прерывается.
`CONTEXT_WINDOW_EXCEEDED` и `NO_ADAPTER` аккаунт не меняют. Максимум `maxSwitches` попыток
(по умолчанию 3); журнал — `ACCOUNT_FAILOVER <from> -> <to> code=…` / `ACCOUNT_FAILOVER none …`.
Переигровка возможна, пока не пришёл содержательный чанк (текст/рассуждение/вызов инструмента);
служебные `start`/`block-start`/`usage`/`finish` не считаются контентом.

Ядро DSH не патчится: плагин регистрирует адаптер через `ctx.llm.registerAdapter()` и
делегирует вызов публичным `ctx.llm.stream()`. Настройки — в профиле
(`$DSH_HOME/profiles/<profile>/cordis.patch.yml`).

## Настройки / Configuration

```yaml
- id: dsh-autorouter
  config:
    log: /var/log/dsh-autorouter.log
    cheapMaxChars: 6000
    reasonerMaxChars: 40000
    chain:
      - { provider: deepseek-web, model: deepseek-chat, effort: high }
      - { provider: deepseek-web, model: deepseek-chat, effort: max }
      - { provider: deepseek-web, model: deepseek-reasoner, effort: high }
      - { provider: deepseek-web, model: deepseek-reasoner, effort: max }
      - { provider: zai, model: glm-5.3-flash, effort: low }
      - { provider: zai, model: glm-5.3-flash, effort: high }
      - { provider: zai, model: glm-5.3-flash, effort: max }
      - { provider: deepseek-official, model: deepseek-flash, effort: low }
      - { provider: deepseek-official, model: deepseek-flash, effort: high }
      - { provider: deepseek-official, model: deepseek-flash, effort: max }
    accountFailover:
      enabled: true
      command: /usr/local/sbin/x1o-deepseek-web-failover
      timeoutMs: 45000
      retryDelayMs: 700
      maxSwitches: 3
```

`chain` можно переопределить; `complexMarkers` / `parallelMarkers` / `failoverCodes` — списками.
Ручной выбор усилия в селекторе (`reasoningEffort`) перекрывает `effort` записей цепочки.
Старые ключи `routes.cheap/deep/api` больше не используются; если `chain` не задан — берётся
цепочка по умолчанию.

## Журнал / Log

```
2026-12-16T09:20:00.000Z route=simple deepseek-web/deepseek-chat@high -> ... chars=12 reason="короткий простой запрос"
2026-12-16T09:20:01.000Z FAILOVER deepseek-web/deepseek-chat@high -> deepseek-web/deepseek-chat@max code=AUTH
2026-12-16T09:20:02.000Z FAIL deepseek-web/deepseek-chat@max code=AUTH (запасного хода нет)
```

Первая строка каждого запроса содержит всю цепочку с усилиями; `FAILOVER`/`FAIL` — переходы.

## Тест

```bash
node --check /root/pkgs/dsh-autorouter/index.js
node /root/pkgs/dsh-autorouter/test-failover.mjs   # 27 проверок, в конце mode file final
```

Тест работает со своим временным файлом режима (`DSH_AUTOROUTER_MODE_FILE`,
`/tmp/dsh-autorouter-test-mode.json`) и боевой `/var/lib/dsh-autorouter/mode.json` не трогает.

## Совместимость

`engines.dsh: ^0.3.0-rc.2`, Node.js ≥ 22.19. Проверено на DSH 0.3.0-rc.2.

## 0.3.3 (17.12.2026) — смена аккаунта DeepSeek Web и PROVIDER_ERROR без прерывания задачи

- Живой кейс 17.12.2026: активный аккаунт er-ka получил `40303 CHALLENGE_REQUIRED`, плагин вернул
  `PROVIDER_ERROR`; код не был в `failoverCodes` → `FAIL ... PROVIDER_ERROR (запасного хода нет)`,
  ход завершался ошибкой, владелец вынужденно писал «Продолжай».
- `PROVIDER_ERROR` добавлен в `failoverCodes`. Для `deepseek-web` при переключаемых отказах
  (AUTH/RATE_LIMIT/TRANSPORT/SERVER/PROVIDER_ERROR/HTTP/сеть) вызывается helper
  `accountFailover.command`: probe аккаунтов, выбор следующего живого (второй основной → резерв),
  запись `activeId`, гашение старого транспорта; тот же запрос повторяется на новом аккаунте.
- Если живого аккаунта нет — для канальных кодов и `PROVIDER_ERROR` ставится `mode=api`, веб-записи
  пропускаются, запрос продолжается на API-цепочке без ошибки пользователю.
- `CONTEXT_WINDOW_EXCEEDED` и `NO_ADAPTER` аккаунт не меняют; переполнение контекста по-прежнему
  пропускает повторы той же модели. Журнал: `ACCOUNT_FAILOVER ...`.
- Тест: 27 проверок (PROVIDER_ERROR → API без прерывания; смена аккаунта при PROVIDER_ERROR/AUTH;
  нет аккаунта → API; старые сценарии).

## 0.3.2 (16.12.2026) — failover на переполнение контекста и транзиентные сбои

- В `failoverCodes` добавлены `CONTEXT_WINDOW_EXCEEDED`, `SERVER`, `TRANSPORT`, `EMPTY_RESPONSE`,
  `HTTP_500`, `HTTP_502`, `HTTP_503`, `HTTP_504`. Живой кейс: `FAIL deepseek-web/deepseek-chat@high
  code=CONTEXT_WINDOW_EXCEEDED (запасного хода нет)` — теперь запрос уходит к следующей модели.
- Глобальный `mode=api` переключает только `modeSwitchCodes` (отказ канала); переполнение
  контекста и разовые ошибки модели режим не трогают, поэтому веб-канал не «выключается» навсегда.
- При `CONTEXT_WINDOW_EXCEEDED` пропускаются повторы той же модели (`provider/model`) с другим усилием.
- Тест: 22 проверки (добавлены HTTP_500 и CONTEXT_WINDOW_EXCEEDED сценарии).

## 0.3.1 (16.12.2026) — устойчивость и изоляция теста

- При переключаемом отказе `deepseek-web` оставшиеся веб-записи цепочки в этом же запросе
  пропускаются (раньше после `AUTH`/`QUOTA` делались ещё 3 заведомо неуспешных веб-вызова).
- Путь файла режима переопределяется переменной `DSH_AUTOROUTER_MODE_FILE`; тест пишет только
  во временный файл и не может оставить прод в `mode=api`.
- Строка `start plugin dsh-autorouter <версия>` берёт версию из `package.json`.
- Тест: 20 проверок, включая пропуск веб-записей после отказа (в 0.3.2 — 22).

## 0.3.0 (16.12.2026) — приоритетная цепочка моделей

- Новая логика: старт по ступени сложности (simple → chat high, complex → reasoner high,
  large/parallel → reasoner max) + цепочка из 10 моделей/усилий (DeepSeek Web → GLM-5.3-Flash →
  DeepSeek-V4.1-Flash), переход вниз по цепочке при переключаемом отказе; повторы одного
  провайдера с разным усилием допускаются (как в списке приоритетов).
- `mode=api` пишется только при переключаемом отказе `deepseek-web`; сбой `zai` /
  `deepseek-official` и не-переключаемые коды режим не меняют.
- В `mode=api` веб-модели исключаются, старт у `glm-5.3-flash` по усилию ступени.
- Журнал: `route=<ступень> provider/model@effort -> ...`, `FAILOVER ...@effort -> ...`.
- Тест обновлён под новую логику (20 проверок).

## 0.2.0 (16.12.2026)

- Цепочка target → fallback → api, `mode=api` только при отказе `deepseek-web`,
  переигровка до первого содержательного чанка, failover в `finish`-ошибке.
