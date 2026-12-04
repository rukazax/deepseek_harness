# dsh-x1o-autorouter

Виртуальный провайдер `autorouter` для DeepSeek Harness: под каждый запрос выбирает самый дешёвый
достаточный маршрут (длина промпта, сложность, параллельность) и бесшумно переезжает на платный API,
если бесплатный веб-канал недоступен. Ядро DSH не патчится — плагин живёт в профиле.

English documentation: [README.md](./README.md).

## Зачем

Веб-версия DeepSeek (`chat.deepseek.com`) бесплатна, но ограничена: один запрос за раз, ~60 с на
ответ, 16k вывода и протухающее состояние входа. Официальный API платный, зато стабильный,
параллельный и без этих потолков. Выбирать модель вручную на каждом сообщении — лишняя работа,
поэтому решает плагин.

## Как работает

```mermaid
flowchart TD
    A[Запрос агента] --> B{Служебный запрос?<br/>purpose задан}
    B -- да --> C[cheap: deepseek-web/deepseek-chat]
    B -- нет --> D{Анализ последнего<br/>сообщения пользователя}
    D --> E{Параллельная задача<br/>или длина > 40 000}
    E -- да --> F[api: deepseek-official/deepseek-flash]
    E -- нет --> G{Длина ≥ 6 000,<br/>маркер сложности,<br/>≥ 3 блоков кода}
    G -- да --> H[deep: deepseek-web/deepseek-reasoner]
    G -- нет --> C
    C --> I{Ответ получен?}
    H --> I
    I -- ошибка AUTH/QUOTA/TIMEOUT --> F
    F --> J[Ответ агента]
    I -- да --> J
```

Плагин регистрирует адаптер через `ctx.llm.registerAdapter()` и делегирует вызов публичным
`ctx.llm.stream()`. Настройки живут в профиле DSH
(`$DSH_HOME/profiles/<profile>/cordis.patch.yml`), поэтому обновление DSH их не перезаписывает.

## Установка

```bash
dsh plugin --profile web add dsh-x1o-autorouter
# или прямо из этого репозитория
dsh plugin --profile web add github:rukazax/deepseek_harness#packages/dsh-x1o-autorouter
```

Затем выберите **AutoRouter · авто** (`autorouter/auto`) в композере или сделайте её дефолтом:

```yaml
- id: agent-default-model
  config:
    provider: autorouter
    model: auto
```

## Настройки

```yaml
- id: x1o-autorouter
  config:
    log: /var/log/x1o-autorouter.log
    cheapMaxChars: 6000        # до этой длины — самый дешёвый маршрут
    reasonerMaxChars: 40000    # дальше — сразу API
    routes:
      cheap: { provider: deepseek-web, model: deepseek-chat }
      deep: { provider: deepseek-web, model: deepseek-reasoner }
      api: { provider: deepseek-official, model: deepseek-flash }
```

`complexMarkers`, `parallelMarkers` и `failoverCodes` принимают явные списки.

## Журнал

```
2026-12-04T12:19:18.648Z route=cheap deepseek-web/deepseek-chat chars=242 reason="короткий простой запрос"
2026-12-04T12:19:44.476Z route=deep deepseek-web/deepseek-reasoner chars=7218 reason="длина 7218 ≥ 6000"
2026-12-04T12:20:00.982Z route=api deepseek-official/deepseek-flash chars=46189 reason="длина 46189 > 40000"
2026-12-04T12:22:05.710Z FAILOVER deepseek-web/deepseek-chat -> deepseek-official/deepseek-flash code=AUTH
```

Формат: `route=<маршрут> <провайдер/модель> chars=<длина> reason="<причина>"`, отказы —
`FAILOVER <откуда> -> <куда> code=<код>`.

## Проверка (04.12.2026, DSH 0.2.2-rc.5)

| Запрос | Длина | Маршрут в логе | Фактическое подтверждение |
|---|---|---|---|
| «2 + 2, одним словом» | 242 симв. | `cheap` → `deepseek-web/deepseek-chat` | ledger веб-канала `ok:true, ms=6839` |
| тех. текст, «о чём он» | 7 218 симв. | `deep` → `deepseek-web/deepseek-reasoner` | ledger `ok:true` |
| текст 46k, «сколько раз слово» | 46 189 симв. | `api` → `deepseek-official/deepseek-flash` | ответ 73 с, 400k токенов, кэш промпта 90% |
| «столица Франции» после смерти веб-токена | 36 симв. | `cheap` → **FAILOVER** `api` | ledger `ok:false code=AUTH`, ответ за 1 с |

## Ограничения

- Виртуальный провайдер: в истории сессии запрос значится как `autorouter/auto`, фактический
  маршрут виден только в журнале плагина.
- Стриминг начинается после первого содержательного чанка — отказ можно переиграть без пустого
  ответа, ценой чуть более поздних первых байт.
- Failover покрывает отказы до первого чанка контента; обрыв посреди ответа не переигрывается.
- Счётчик токенов считает внешняя модель, поэтому внутренние значения приблизительны.

## Совместимость

`engines.dsh: >=0.2.2-rc.1 <0.3.0-0`, Node.js ≥ 22.19.
