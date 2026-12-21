# AutoRouter-Polz

Виртуальный провайдер `autorouter-polza` для DeepSeek Harness.

- Под каждую задачу выбирает **самую бюджетную подходящую модель** из пулов
  (`simpleModels`, `complexModels`, `largeModels`) и **самого бюджетного
  официального провайдера** этой модели по эффективной цене (вход + выход +
  чтение кэша, с учётом тарифных окон провайдера).
- Учитывает длину/маркеры задачи, наличие инструментов и картинок, выбранный
  уровень рассуждений и доступное окно контекста.
- Хранит выбор в пределах сессии (sticky), чтобы не терять кэш промптов;
  переключается при смене ступени/нехватке контекста.
- В области модели показывает бейдж `AutoRouter-Polz`, имя текущей модели и
  её иконку (как в каталоге Polza).
- При ошибке провайдера до первого содержательного чанка перебирает следующих
  кандидатов (до 8 попыток), запоминает cooldown провайдера/семейства (24 ч при
  лимите инструментов).
- Sticky-маршруты и последний маршрут сохраняются в
  `$DSH_HOME/autorouter-polza/state.json`; cooldown — в `provider-cooldown.json`.
- Ключ берётся из `POLZA_API_KEY` (хранилище DSH/окружение). Неофициальные
  провайдеры по умолчанию исключены (`allowUnofficialProviders: false`).
- Журнал решений — `/var/log/dsh-autorouter-polza.log`.

## Настройки (строка `autorouter-polza` в `cordis.patch.yml`)

| Ключ | По умолчанию | Назначение |
|---|---|---|
| `baseURL` | `https://polza.ai/api` | Корень API Polza |
| `apiKeyEnv` | `POLZA_API_KEY` | Имя ключа в DSH credentials |
| `catalogTtlHours` | `6` | TTL каталога моделей и цен |
| `log` | `/var/log/dsh-autorouter-polza.log` | Журнал решений |
| `cheapMaxChars` / `reasonerMaxChars` | `6000` / `40000` | Пороги ступеней simple/complex/large |
| `allowUnofficialProviders` | `false` | Разрешить неофициальных провайдеров |
| `defaultOutputTokens` | `1024` | Оценка выхода при сравнении цен |
| `charsPerToken` | `3.0` | Оценка токенов до первого usage |
| `simpleModels` / `complexModels` / `largeModels` | см. `lib/router.js` | Пулы моделей по ступеням |

Ограничения: качество модели оценивается только пулом; вне официальных
провайдеров Polza не выбираются; стоимость cache-write/image/web-search-тарифов не
оценивается (только prompt/cacheRead/completion, RUB); при отсутствии ключа/каталога запрос
завершается ошибкой `MISSING_CREDENTIAL`/`SERVER`.
