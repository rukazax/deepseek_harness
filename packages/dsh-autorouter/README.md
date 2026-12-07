# dsh-autorouter

Виртуальный провайдер `autorouter` для DeepSeek Harness: под каждый запрос выбирает самый
дешёвый достаточный маршрут и бесшумно переезжает на API, если бесплатный веб-канал отказал.

A virtual `autorouter` provider for DeepSeek Harness: picks the cheapest adequate route per
request and silently fails over to the paid API route when the free web route fails.

## Зачем / Why

Веб-версия DeepSeek бесплатна, но упирается в лимиты (один запрос за раз, ~60 с, 16k вывода,
протухающий токен). API платный, зато стабильный и параллельный. Ручное переключение модели
на каждом сообщении — лишняя работа, поэтому решение принимает плагин.

## Как работает / How it works

```mermaid
flowchart TD
    A[Запрос агента] --> B{Служебный запрос?<br/>purpose задан}
    B -- да --> C[cheap: deepseek-web/deepseek-chat]
    B -- нет --> D{Анализ последнего<br/>сообщения пользователя}
    D --> E{параллельная задача<br/>или длина > 40 000}
    E -- да --> F[api: deepseek-official/deepseek-flash]
    E -- нет --> G{длина ≥ 6 000,<br/>маркер сложности,<br/>≥ 3 блоков кода}
    G -- да --> H[deep: deepseek-web/deepseek-reasoner]
    G -- нет --> C
    C --> I{Ответ пришёл?}
    H --> I
    I -- ошибка AUTH/QUOTA/TIMEOUT --> F
    F --> J[Ответ агента]
    I -- да --> J
```

Ядро DSH не патчится: плагин регистрирует адаптер через `ctx.llm.registerAdapter()` и
делегирует вызов публичным `ctx.llm.stream()`. Настройки живут в профиле DSH
(`$DSH_HOME/profiles/<profile>/cordis.patch.yml`), поэтому обновление DSH их не затрагивает.

## Установка / Install

```bash
# из локального каталога пакета
dsh plugin --profile web add /root/pkgs/dsh-autorouter
# или из репозитория
dsh plugin --profile web add github:rukazax/deepseek_harness#packages/dsh-autorouter
```

Затем выберите модель **AutoRouter · авто** (`autorouter/auto`) — или сделайте её дефолтом:

```yaml
- id: agent-default-model
  config:
    provider: autorouter
    model: auto
```

## Настройки / Configuration

```yaml
- id: dsh-autorouter
  config:
    log: /var/log/dsh-autorouter.log
    cheapMaxChars: 6000        # до этой длины — самый дешёвый маршрут
    reasonerMaxChars: 40000    # дальше — сразу API (веб не переварит)
    routes:
      cheap: { provider: deepseek-web, model: deepseek-chat }
      deep: { provider: deepseek-web, model: deepseek-reasoner }
      api: { provider: deepseek-official, model: deepseek-flash }
```

`complexMarkers` / `parallelMarkers` / `failoverCodes` можно переопределить списками.

## Журнал / Log

```
2026-12-04T12:40:01.123Z route=cheap deepseek-web/deepseek-chat chars=28 reason="короткий простой запрос"
2026-12-04T12:41:12.004Z route=deep deepseek-web/deepseek-reasoner chars=812 reason="маркер сложности"
2026-12-04T12:42:30.771Z FAILOVER deepseek-web/deepseek-chat -> deepseek-official/deepseek-flash code=AUTH
```

Формат: `route=<маршрут> <провайдер/модель> chars=<длина> reason="<причина>"`, отказы —
`FAILOVER <откуда> -> <куда> code=<код>`.

## Ограничения / Limitations

- Плагин виртуальный: в истории сессии запрос значится как `autorouter/auto`, фактический
  маршрут виден только в журнале плагина.
- Стриминг начинается после первого содержательного чанка: первые байты могут прийти чуть
  позже, зато отказ можно переиграть без пустого ответа.
- Failover срабатывает только пока не пришёл контент; обрыв посреди ответа не переигрывается.
- Стоимость считает внешняя модель (`autorouter/auto`), поэтому внутренние счётчики токенов
  приблизительны.

## Совместимость / Compatibility

`engines.dsh: >=0.2.2-rc.1 <0.3.0-0`, Node.js ≥ 22.19. Проверено на DSH 0.2.2-rc.5.
