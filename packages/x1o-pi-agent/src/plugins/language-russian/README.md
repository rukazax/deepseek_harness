# Русский языковой плагин PI WEB (`language-russian`)

Браузерный плагин локализации для **PI WEB** (`@jmfederico/pi-web` 1.202612.4, `https://x1o.ru/pi/`).
Переводит интерфейс PI WEB, встроенных плагинов и новых core-разделов на русский язык:
**75 namespace × 2093 ключа** — 64 namespace / 1836 ключей из эталонного `language-swedish`
плюс 11 новых namespace и 257 дополнительных ключей, извлечённых из установленных бандлов PI WEB
(их нет в `language-swedish`/`language-spanish`).

Статус: **включён и проверен** 2026-12-16. Сервер: x1o.ru.

## Что переведено

| Показатель | Значение |
|---|---|
| Namespaces | **75**: 64 из `language-swedish` + 11 новых (`core.*` — 8, `plugin:*` — 3); ещё в 17 существующих namespace добавлены новые ключи |
| Ключей | **2093**: 1836 из `language-swedish` + 257 дополнительных (83 в существующих namespace + 174 в новых) |
| Строк с кириллицей | 2050 / 2093 (97,95 %) |
| Строк, оставшихся латиницей | 43 — только технические имена, шаблоны плейсхолдеров, клавиши и название набора иконок (`Git`, `MCP`, `PI WEB`, `URL`, `ID`, `JSON`, `Tab`, `Backspace`, `Escape`, `Control C`, `Home`, `End`, `Delete`, `Meta B/F`, `Relays`, `Material`, `{project} / {workspace}`) |
| Строк, идентичных источнику | 40 — все технические/шаблонные (проверено: шведских букв `åäö` не осталось, английские фразы переведены) |
| ICU-сообщений | 151, из них 43 с `plural`; добавлено 134 русские формы `few`/`many` |
| Плейсхолдеры/теги | 346 строк с простыми `{...}` и 29 строк с тегами — мультимножества совпадают; ICU-структура проверена по AST |

Основной перевод (1836 строк) сделан с шведского (`language-swedish`), испанский
(`language-spanish`) использовался как подсказка по смыслу. Дополнительные 257 строк переведены
с английского исходника из бандлов PI WEB (`tools/extra-sources.json`). Стиль — живой деловой
русский; терминология единая: сессия, рабочая область, проект, машина, шлюз, плагин, пакет,
терминал, файлы, настройки, сессионный демон, тема, горячие клавиши, чат, сообщение, вложение,
ветка, рабочее дерево, инструмент, провайдер, модель, промпт. Технические имена (`Git`, `MCP`,
`PI WEB`, `DSH`, `Pi`, `x1o.ru`, команды, пути, модели) не переводятся.

> **Русские формы множественного числа.** В `plural`-сообщениях добавлены ветки `few` и `many`
> (например, `1 файл / 2 файла / 5 файлов`), при этом все исходные ветки (`=0`, `one`, `other`, …)
> сохранены. PI WEB форматирует каталог с локалью `ru` через `Intl.PluralRules('ru')`, поэтому это
> даёт грамматически верные формы. Все 2093 сообщения прогнаны через `IntlMessageFormat` (3607
> прогонов, 0 ошибок).

### Новые namespace и ключи (сверх `language-swedish`)

| Namespace | Ключей | Что закрывает |
|---|---|---|
| `plugin:mcp-manager:panel` | 65 | вкладка **MCP** и действие «Управление серверами MCP» |
| `plugin:scheduled-tasks:dashboard` | 81 | панель «Запланированные задачи (бета)» |
| `plugin:pi-web.audio:preview` | 2 | превью аудио в Files |
| `core.settingsConfigUpdate` | 4 | «Управляется переменной …», «Источник: …», «Сбросить сохранённое переопределение» |
| `core.settingsFileIconTheme` | 6 | секция «Значки файлов» в Settings → General |
| `core.settingsRestart` | 6 | диалог/действие перезапуска служб |
| `core.notices` | 2 | панель уведомлений сессии |
| `core.activityBadge` | 1 | бейдж «Нужен ввод» |
| `core.conversationSyncNotice` | 3 | уведомления об устаревшем/необновлённом чате |
| `core.listReorder` | 2 | озвучка перемещения элементов |
| `core.transcript-renderer` | 2 | переключатель вида транскрипта |
| `plugin:themes:themes` (+2 ключа) | 2 | `materialName`, `materialDescription` (набор иконок Material) |
| `core.appShell` (+13), `core.sessionCleanup` (+17), `core.settingsGeneral` (+7), `core.askUser` (+5), `core.sessionNotifications` (+4), `plugin:git:panel` (+4), `plugin:updates:panel` (+9), `core.sessionNavigation` (+3), `core.projectWorkspace` (+3), `core.settingsSessiond` (+3), `core.settingsTheme` (+3), `core.appFeedback` (+2), `core.chatTranscript` (+2), `core.extensionDialogs` (+2), `core.restart` (+2), `core.routeFeedback` (+2) | 83 | новые ключи в существующих namespace (перестановка вкладок, очистка сессий, настройки, обновления, Git staged/unstaged и т.д.) |

Источник новых ключей — `tools/extract-extra.mjs`: он разбирает `registerMessages(...)` в
`dist/client/assets/main-*.js`, `dist/pi-web-plugins/*` и `dist/pi-packages/*`, вычисляет
`plugin:<pluginId>:<ns>` (id берётся из `package.json`), достаёт английские сообщения и пишет
`tools/extra-sources.json` + `tools/extra-namespaces.json`. Для `plugin:themes:themes` новые ключи
добавлены к существующему namespace (в core-бандле он называется `themes` и отдаётся хосту как
`plugin:themes:themes`).

## Состав

| Путь | Назначение |
|---|---|
| `/opt/pi-agent/plugins/language-russian/` | сам плагин (исходники и артефакты) |
| `package.json` | `@pi-web/language-russian-plugin`, `id: language-russian`, `defaultEnabled: false`, `browserRoot: "."`, `module: pi-web-plugin.js` |
| `pi-web-plugin.js` | `apiVersion: 5`, `name: "Русский / Russian"`, `locale: "ru"`, регистрирует 75 namespace |
| `catalogs.js` | ESM-каталог: 75 namespace × 2093 ключа (генерируется скриптом) |
| `tools/translate.py` | перевод через LLM API, кэш, батчи, ретраи, генерация `catalogs.js` (sv + extra) |
| `tools/extract-extra.mjs` | извлечение отсутствующих в sv namespace/ключей из установленных бандлов PI WEB |
| `tools/icu-check.mjs` | проверка ICU/AST, аргументов, тегов, русских plural-форм |
| `tools/validate.mjs` | полная приёмочная валидация: эталон = sv (64/1836) ∪ extra (11 новых namespace и 257 ключей) |
| `tools/sync-namespaces.mjs` | синхронизация списка namespace в `pi-web-plugin.js` (sv + extra) |
| `tools/ui-smoke.cjs` | headless-проверка UI (Playwright + Chromium), 54 проверки |
| `tools/extra-sources.json`, `tools/extra-namespaces.json` | английские исходники и список extra-namespace |
| `tools/translations.ru.json` | кэш переводов (2093 строки; удобно править точечно) |
| `tools/translation-report.json`, `tools/validation-report.json`, `tools/validation.log`, `tools/ui-smoke.log` | отчёты и логи |
| `assets/ui-ru.png`, `assets/mcp-ru.png`, `assets/settings-general-ru.png`, `assets/settings-plugins-ru.png` | скриншоты headless-проверки |
| `/root/.pi-web/plugins/language-russian` | симлинк на `/opt/pi-agent/plugins/language-russian` (локальный плагин PI WEB) |
| `/root/.config/pi-web/config.json` | конфиг PI WEB: `installationName`, `defaultLocalization`, `plugins.language-russian.enabled` |
| `/etc/systemd/system/pi-web-server.service.d/10-ru-locale.conf` | enforcement локали через `PI_WEB_DEFAULT_LOCALIZATION` |
| `/root/.pi/agent/APPEND_SYSTEM.md` | дополнение системного промпта Pi: отвечать по-русски, технические имена не переводить |

Бэкап исходного конфига PI WEB: `/root/.config/pi-web/config.json.bak-before-ru-20261216-163702`.

## Как включено

1. **Плагин** подключён симлинком в `~/.pi-web/plugins/language-russian`; `PI_WEB_DATA_DIR` не задан,
   поэтому используется `/root/.pi-web/plugins`. Пересборка PI WEB не требуется.
2. **`/root/.config/pi-web/config.json`** (существующие поля сохранены, секретов нет):
   ```json
   {
     "installationName": "Pi-агент x1o.ru",
     "defaultLocalization": {
       "language": "ru",
       "formatLocale": "ru-RU",
       "timeZone": "Europe/Moscow",
       "hourCycle": "h23"
     },
     "plugins": { "language-russian": { "enabled": true } }
   }
   ```
3. **Enforcement для всех браузеров** (drop-in systemd, чтобы уже сохранённый выбор языка в браузере
   не перекрыл русский):
   ```ini
   [Service]
   Environment="PI_WEB_DEFAULT_LOCALIZATION={\"language\":\"ru\",\"formatLocale\":\"ru-RU\",\"timeZone\":\"Europe/Moscow\",\"hourCycle\":\"h23\"}"
   ```
   Применено: `systemctl daemon-reload && systemctl restart pi-web-server` (перезапущен **только
   gateway**; `pi-web-sessiond` не перезапускался, дежурная Pi-сессия не затронута).
   `/api/config` показывает `enforcedSettings` по четырём полям `/defaultLocalization/*` и источник
   `PI_WEB_DEFAULT_LOCALIZATION`; в UI поля «Язык интерфейса», «Региональный формат», «Часовой пояс»,
   «Формат времени» заблокированы — это ожидаемо. В списке языков: «английский (en)», «русский (ru)».
4. **`/root/.pi/agent/APPEND_SYSTEM.md`** — короткое дополнение системного промпта Pi (язык ответов и
   формат отчётов). Pi подхватывает `<agent-dir>/APPEND_SYSTEM.md` (`resource-loader.js`,
   `discoverAppendSystemPromptFile`). Проверено эфемерным запуском:
   `pi-agent-run pi --print --no-session --no-tools --no-mcp "…"` — Pi ответил по-русски со ссылкой
   на добавленное правило; новых Pi-сессий не создано.

## Как проверить

```bash
# 1. Полная валидация каталога, плагина и форматирования
cd /opt/pi-agent/plugins/language-russian && node tools/validate.mjs

# 2. Сервер и конфиг
curl -s -H 'Host: x1o.ru:8504' http://127.0.0.1:8504/api/pi-web/health
curl -s -H 'Host: x1o.ru:8504' http://127.0.0.1:8504/api/config | python3 -m json.tool | grep -A12 -E 'defaultLocalization|enforcedSettings'

# 3. Headless-браузер (нужны Playwright и Chrome; gateway должен работать)
NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs

# 4. Дежурная Pi-сессия и сервисы
agent-link health
agent-link list | grep -A3 '^Pi:'
systemctl show pi-web-server pi-web-sessiond -p Id -p ActiveState -p ActiveEnterTimestamp
```

Результат на 2026-12-16: `validate.mjs` — **0 ошибок** (75/75 namespace, 2093/2093 ключа,
2050/2093 с кириллицей, 2093 сообщения / 3607 прогонов форматирования); `ui-smoke.cjs` — **54/54
проверки** (главная, MCP-вкладка, чат/дежурная сессия, палитра действий, Settings → General
(включая «Значки файлов» и «Управляется переменной …»), Settings → Плагины PI WEB); `agent-link
health` — `PI WEB: ok`, `DSH: ok`; дежурная сессия `01a27ee7-9f13-7052-b40d-cce92d1e2d18`
(`Pi-agent — дежурный`, 3 сообщения) на месте; `pi-web-sessiond` с 15:31:28 не перезапускался;
консоль/сеть браузера без ошибок.

## Как обновлять при апдейте PI WEB

1. Извлечь новые/изменившиеся строки из установленных бандлов:
   ```bash
   cd /opt/pi-agent/plugins/language-russian
   node tools/extract-extra.mjs
   ```
   Скрипт обновит `tools/extra-sources.json` и `tools/extra-namespaces.json` (для `language-swedish`
   и для новых namespace/ключей). Если в логе есть `WARN: could not extract ...` для namespace,
   которого нет в sv, — проверить файл вручную (обычно изменилась структура объекта сообщений).
2. Доперевести новые/изменённые строки (кэш сохраняет уже переведённое; переводятся только
   отсутствующие/невалидные ключи; для точечного исправления — `--ids`/`--force`):
   ```bash
   python3 tools/translate.py --provider deepseek --batch-size 80 --concurrency 4
   # или --provider auto (сначала Z.ai glm-5.3-flash, при сбоях DeepSeek) / --provider zai
   ```
   По умолчанию `--provider auto`: Z.ai → DeepSeek; реальные прогоны 16.12.2026 выполнены через
   `--provider deepseek` (DeepSeek `deepseek-flash`, thinking отключён): Z.ai `glm-5.3-flash` тоже
   проверен и даёт валидный JSON, но медленнее (~18 с против ~4–5 с на 60 строк). Ключи читаются из
   `/run/x1o/secrets.env` (`ZAI_CODING_KEY`/`ZAI_API_KEY`, `DEEPSEEK_API_KEY`), значения не печатаются.
3. Синхронизировать список namespace в плагине (sv + extra):
   ```bash
   node tools/sync-namespaces.mjs
   ```
4. Проверить и перезагрузить вкладку браузера:
   ```bash
   node tools/validate.mjs
   NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs
   ```
   Плагин браузерный: для его изменений достаточно перезагрузки вкладки. Перезапускать
   `pi-web-sessiond` без отдельной необходимости нельзя (прерывает Pi-сессии); `pi-web-server`
   перезапускать только при изменении gateway-конфига/кода.
5. Если PI WEB добавит новые UI-строки вне `registerMessages`/каталогов (см. ниже) — их нужно
   добавлять в `tools/extra-sources.json` вручную либо отдельным патчем пакета.

## Что осталось английским и почему

После добавления 11 namespace и 257 ключей в проверенных экранах (главная, чат, MCP, Settings →
General/Плагины, палитра действий) явных английских пунктов меню и подписей не осталось, кроме
перечисленного ниже.

1. **`private-input` (пакет `@jmfederico/pi-web-private-input`, форма запроса секрета).** Его
   браузерный плагин `dist/pi-packages/private-input/browser/pi-web-plugin.js` не вызывает
   `registerMessages`/`localization` — строки были зашиты в код по-английски. **16.12.2026
   переведена скриптом** `tools/patch-private-input.py` (30 строк: «Сохранить секрет», «Показать/
   Скрыть секрет», «Однострочный/Многострочный ввод», «Сохранить файл», «Отмена», «Проверить
   статус», «Сообщить о прерывании», «Уведомить агента», статусы и ошибки; `name: "Приватный ввод"`).
   Бэкап оригинала — `tools/backups/pi-web-plugin.private-input.orig.js`; `node --check` OK;
   **после обновления PI WEB запустить скрипт повторно** (идемпотентно; `--check` покажет, если
   строки изменились). Сама форма в браузере не проверялась — появляется только при запросе
   секрета агентом; `ui-smoke` после патча и перезапуска `pi-web-server` — 54/54, ошибок консоли нет.
2. **`session-naming` (серверное расширение Pi).** Сообщения вида
   `Automatic naming failed; using the first request as a fallback` — это stderr/лог, а не UI;
   переводу не подлежат.
3. **Сырые значения и диагностика хоста:** `bundled` в происхождении плагина (рядом с переведённым
   «встроенный»), `config` в «Источник: config», пути, имена проектов/сессий, названия моделей и
   провайдеров (`deepseek/deepseek-flash`), имена пакетов/плагинов, пользовательский текст переписки,
   команды, логи и сообщения об ошибках.
4. **Технические имена и клавиши** (`Git`, `MCP`, `mcp.json`, `URL`, `JSON`, `PI WEB`, `Relay`,
   `Relays`, `Tab`, `Backspace`, `Escape`, `Control C`, `Home`, `End`, `Delete`, `Meta B/F`) и
   название набора иконок **Material** оставлены намеренно. `Material` — собственное имя набора
   иконок; в `plugin:themes:themes.materialName` сохранено как «Material», описание переведено.

## Что не проверено

- Полный визуальный обход **всех** панелей (Files, Git, Terminal, Updates, Workflows, Workspace Tasks,
  Scheduled tasks, темы, Mermaid) в браузере не делался: их строки покрыты структурной валидацией и
  `IntlMessageFormat`; визуально проверены главная, список сессий/чат, MCP-вкладка, палитра действий,
  Settings → General и Settings → Плагины PI WEB.
- Форма `private-input` в браузере не проверялась (см. выше — строки зашиты в пакете).
- Сценарий с заранее сохранённым в браузере английским языком отдельно не воспроизводился:
  enforcement проверен через `enforcedSettings` в `/api/config` и контекст браузера с `locale: en-US`
  (UI всё равно русский, селектор языка заблокирован).
- Удалённые машины и другие браузеры не проверялись; плагин браузерный, каталог отдаётся gateway.
- Апгрейд PI WEB с новыми строками не выполнялся; процедура описана выше.
- Машинный перевод + выборочная ручная вычитка (терминология, plural-формы, грамматика); полная
  человеческая вычитка всех 2093 строк не заявляется. Известные правки 16.12.2026: «чат» вместо
  «беседа/переписка», «ответвление» вместо «ветвление», «Службы», «Коррекция/После ответа» для
  steer/follow-up, исправлены формы множественного числа в очистке сессий и предпросмотре лидера.
