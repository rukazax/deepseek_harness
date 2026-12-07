# Changelog

## 2026-12-08 — DSH для Android 1.2.0: дополнительные ссылки в отдельном окне / DSH for Android 1.2.0: extra links open in their own window

RU: ссылки, которые раньше либо улетали в системный браузер, либо терялись, теперь открываются внутри приложения. Причина найдена по логам nginx: приложение (UA `…FCP-N49; wv`) скачивало `/browser/vnc.html` и скрипты (200), но апгрейда `GET /browser/websockify` (101) от него не было вовсе — страница открывалась внутри превью DSH, где WebSocket не поднимается; десктопный Chrome в это же время получал 101 и мегабайты кадров. Добавлено `LinkActivity` — отдельное окно с собственным топ-level WebView (свои cookies, загрузки, закрытие крестиком), куда уходят: внешние хосты, пути `/browser/`, а также popup‑окна (`setSupportMultipleWindows` + `onCreateWindow` с временным WebView, перехватывающим адрес). `mailto:`/`tel:`/`intent:` остаются системным приложениям. В меню ⋮ добавлен переключатель «Ссылки: в приложении / в браузере». Проверено: сборка (versionCode 5), `apksigner verify`, `aapt2 dump xmltree` (LinkActivity в манифесте), класс в dex. На устройстве не запускалось.

EN: links that used to be kicked to the system browser or silently dropped now open inside the app. The cause was found in the nginx logs: the app (`UA …FCP-N49; wv`) fetched `/browser/vnc.html` and its scripts (200) but never issued a `GET /browser/websockify` upgrade (101), while desktop Chrome at the same time got 101 and megabytes of frames — the page was opening inside the DSH preview, where the WebSocket never comes up. Added `LinkActivity`: a separate window with its own top-level WebView (own cookies, downloads, close button), used for external hosts, `/browser/` paths and popups (`setSupportMultipleWindows` + `onCreateWindow` with a temporary WebView that captures the address). `mailto:`/`tel:`/`intent:` still go to system apps. A "Ссылки: в приложении / в браузере" switch was added to the ⋮ menu. Verified: build (versionCode 5), `apksigner verify`, `aapt2 dump xmltree` (LinkActivity registered), class present in dex. Not run on a device.

## 2026-12-08 — DSH для Android 1.1.1: экран без шапки / DSH for Android 1.1.1: headerless full-height layout

RU: убрана собственная верхняя панель «DSH · x1o.ru» — по умолчанию страница занимает всю высоту экрана, остаются только системные отступы (статус-бар/вырез/навбар/клавиатура). Меню больше не висит постоянно: панель с ⋮ появляется свайпом вниз от верхней кромки (жест расширен до 56 dp, порог 56 dp), там же новый пункт «Полный экран» — скрывает и системный статус-бар (`WindowInsetsController.hide(statusBars)` / `SYSTEM_UI_FLAG_FULLSCREEN`), возвращается свайпом сверху. Настройки запоминаются. Проверено: сборка (versionCode 4), `apksigner verify`, публикация `https://x1o.ru/android/dsh-1.1.1.apk`. На устройстве не запускалось.

EN: the app's own top bar ("DSH · x1o.ru") is gone — by default the page uses the full screen height, keeping only system insets (status bar/cutout/nav bar/IME). The menu is no longer always visible: the bar with the ⋮ button appears on a downward swipe from the top edge (gesture zone and threshold widened to 56 dp), and it carries a new "Полный экран" item that also hides the system status bar (`WindowInsetsController.hide(statusBars)` / `SYSTEM_UI_FLAG_FULLSCREEN`), restored by a swipe from the top. Settings persist. Verified: build (versionCode 4), `apksigner verify`, publication at `https://x1o.ru/android/dsh-1.1.1.apk`. Not run on a device.

## 2026-12-08 — DSH для Android 1.1.0: управление телефоном с сервера / DSH for Android 1.1.0: server-side phone control

RU: приложение получило канал управления, как у рабочего ПК. На VPS добавлен мост `x1o-phone` (`/opt/x1o-phone/bridge.py`, `x1o-phone.service`, 127.0.0.1:9097, nginx-локация `/phone/`, токен `/etc/x1o-phone/token`), CLI `phone` (status/shot/tap/swipe/text/key/open/apps/close/ui/notif/clip) и схема long-poll: телефон сам опрашивает `https://x1o.ru/phone/poll`, поэтому входящий порт не нужен и NAT не мешает; скриншоты сохраняются в `/var/lib/x1o-phone/shots`. В APK: `ControlService` (foreground, long-poll, разбор команд), `AccessibilityAgent` (жесты `dispatchGesture`, ввод через `ACTION_SET_TEXT`, системные кнопки, дерево экрана), `NotificationAgent` (чтение и сброс уведомлений), `ScreenCapture` (MediaProjection → PNG), диалог «Управление с сервера» с парингом токеном и ссылками на системные разрешения. Дополнительно: скрыта плашка «Артефакты» (`.dsx-dock`), которая перекрывала чат на телефоне. Проверено: протокол моста прогнан локально с эмулятором устройства (команда → poll → result → CLI), доступность через nginx (204 на пустой poll, 403 на неверный токен, `/status` отдаёт устройство), APK собран и подписан (versionCode 3, `apksigner verify` v2/v3), службы и разрешения видны в манифесте (`aapt2 dump xmltree`). На живом устройстве не запускалось: жесты, MediaProjection и служба доступности требуют проверки владельцем. Опубликовано: `https://x1o.ru/android/dsh-1.1.0.apk`.

EN: the app gained a control channel like the desktop PC. On the VPS a new `x1o-phone` bridge was added (`/opt/x1o-phone/bridge.py`, `x1o-phone.service`, 127.0.0.1:9097, nginx location `/phone/`, token at `/etc/x1o-phone/token`), plus a `phone` CLI (status/shot/tap/swipe/text/key/open/apps/close/ui/notif/clip) and a long-poll scheme: the phone polls `https://x1o.ru/phone/poll` itself, so no inbound port is needed and NAT is irrelevant; screenshots land in `/var/lib/x1o-phone/shots`. In the APK: `ControlService` (foreground, long-poll, command dispatch), `AccessibilityAgent` (`dispatchGesture` gestures, `ACTION_SET_TEXT` input, global actions, screen tree), `NotificationAgent` (read and dismiss notifications), `ScreenCapture` (MediaProjection → PNG), and a "Управление с сервера" dialog with token pairing and deep links to system permissions. Also hidden the "Артефакты" dock (`.dsx-dock`) that covered the chat on a phone. Verified: the bridge protocol was exercised locally with a simulated device (command → poll → result → CLI), reachability through nginx (204 on an empty poll, 403 for a wrong token, `/status` reports the device), the APK builds and signs (versionCode 3, `apksigner verify` v2/v3), and the services/permissions appear in the manifest (`aapt2 dump xmltree`). Not run on a physical device: gestures, MediaProjection and the accessibility service need the owner's check. Published: `https://x1o.ru/android/dsh-1.1.0.apk`.

## 2026-12-08 — DSH для Android 1.0.1: системная тема, буфер обмена, размер текста без потолка / DSH for Android 1.0.1: system theme, clipboard, uncapped text size

RU: три исправления в `dsh_android`. **Тема:** приложение было светлым на уровне активити, поэтому WebView всегда докладывал странице `prefers-color-scheme: light`, и автоматическая тема DSH не переключалась. Добавлены ночные ресурсы (`values-night`, `values-night-v31` с ночным сплэшем), `WebSettings.setForceDark` на API 29–32, а на всех версиях — мост `DshAndroid.isNight()` и `window.__dshSetNight()`: если среда всё равно врёт, слой адаптации сам включает ночной набор DSH (`body[data-ds-dark-theme]`, `color-scheme`), но только когда в интерфейсе выбран режим «системная» — ручной выбор светлой/тёмной не перебивается. **Буфер обмена:** `navigator.clipboard` в WebView часто отвечает `NotAllowedError`, поэтому добавлены мостовые `copyText`/`readClipboard` и подмена `navigator.clipboard.writeText/readText`; системное «копировать» в меню выделения работает штатно. **Размер текста:** вместо фиксированных 85–130 % — ползунок 50–300 % и режим «как в системе» (берёт `fontScale` ОС и пересчитывается при его изменении); из viewport убран `maximum-scale`, пинч-зум больше не ограничен. Проверено сборкой (versionCode 2), `apksigner verify` (v2/v3), `aapt2 dump resources` (вариант `(night)` у `AppTheme`) и прогоном слоя адаптации в Chrome с mock-мостом: `writeText` → мост, `readText` → значение из моста, при `data-ds-theme-source=system` и системной ночи страница получает `data-ds-dark-theme` и `color-scheme: dark`, в viewport нет `maximum-scale`. Опубликовано: `https://x1o.ru/android/dsh-1.0.1.apk`, страница установки обновлена.

EN: three fixes in `dsh_android`. **Theme:** the app was light at activity level, so the WebView always reported `prefers-color-scheme: light` and the DSH automatic theme never switched. Added night resources (`values-night`, `values-night-v31` with a dark splash), `WebSettings.setForceDark` on API 29–32, and on every version a bridge (`DshAndroid.isNight()`, `window.__dshSetNight()`): when the environment still reports the wrong scheme, the adaptation layer applies DSH's dark set itself (`body[data-ds-dark-theme]`, `color-scheme`) — but only when the in-app preference is "system", so a manual light/dark choice is never overridden. **Clipboard:** `navigator.clipboard` in WebView frequently answers `NotAllowedError`, so the app exposes `copyText`/`readClipboard` over the JS bridge and replaces `navigator.clipboard.writeText/readText`; the system "copy" action in the selection menu keeps working natively. **Text size:** instead of the fixed 85–130 % steps there is a 50–300 % slider plus a "follow system" mode (takes the OS `fontScale` and updates when it changes); `maximum-scale` is gone from the viewport, so pinch-zoom is no longer capped. Verified by building (versionCode 2), `apksigner verify` (v2/v3), `aapt2 dump resources` (a `(night)` variant of `AppTheme`) and running the adaptation layer in Chrome with a mocked bridge: `writeText` reaches the bridge, `readText` returns the bridge value, with `data-ds-theme-source=system` and a dark system the page receives `data-ds-dark-theme` and `color-scheme: dark`, and the viewport carries no `maximum-scale`. Published: `https://x1o.ru/android/dsh-1.0.1.apk`, install page updated.

## 2026-12-07 — DSH для Android: APK-обёртка под складной экран / DSH for Android: foldable-aware APK wrapper

RU: добавлен `dsh_android/` — нативное приложение-обёртка веб-интерфейса `https://x1o.ru/dsh/` под Honor Magic V3 (и любой Android 8.0+). Собрано без Gradle и без AndroidX: `aapt2 → javac → d8 → zipalign → apksigner`, APK 198 КБ, схемы подписи v2/v3. Ключевое под складной экран: `resizeableActivity` + `screenOrientation="fullUser"` (занимает оба дисплея), `configChanges` на весь набор параметров fold/unfold — активити не пересоздаётся и чат не перезагружается; отступы статус-бара, выреза камеры, навбара и клавиатуры считаются вручную из `WindowInsets` (edge-to-edge на всех версиях). В страницу внедряется `assets/android-adapt.js`: `viewport-fit=cover`, отключение авто-зума и «резинки», скрытие полос прокрутки, расширение зон нажатия мелких кнопок невидимым `::after` (16 из 27 кнопок на 353 dp, 16 из 27 на 718 dp, 14 из 20 на 781 dp) и передача цвета фона в системные бары через JS-мост. Иконка и монохром для themed icons собраны из фирменной `icon-maskable-512.png` пакета `@deepseek-ai/dsh-web-frontend`. Проверено: сборка и `apksigner verify`, структура через `aapt2 dump badging`, слой адаптации — прогоном в Chrome на трёх размерах экранов Magic V3 (353×792, 718×781, 781×718 dp) с замерами DOM: горизонтального переполнения нет, тема определяется верно. На физическом устройстве не запускалось (на VPS нет KVM/эмулятора). APK опубликован: `https://x1o.ru/android/dsh-1.0.0.apk`, страница установки — `https://x1o.ru/dsh-app.html`.

EN: added `dsh_android/` — a native wrapper app for the `https://x1o.ru/dsh/` web UI built for the Honor Magic V3 (and any Android 8.0+). Built without Gradle or AndroidX (`aapt2 → javac → d8 → zipalign → apksigner`), the APK is 198 KB with v2/v3 signatures. Foldable specifics: `resizeableActivity` + `screenOrientation="fullUser"` (fills both displays), and `configChanges` covering every parameter that changes on fold/unfold, so the activity is never recreated and the chat is not reloaded; status bar, cutout, navigation bar and IME insets are computed manually from `WindowInsets` (edge-to-edge on all API levels). `assets/android-adapt.js` is injected into the page: `viewport-fit=cover`, text autosizing and overscroll disabled, scrollbars hidden, small buttons get an invisible `::after` hit area (16 of 27 at 353 dp, 16 of 27 at 718 dp, 14 of 20 at 781 dp), and the page background colour is forwarded to the system bars over a JS bridge. The launcher icon and themed-icon monochrome layer are generated from `icon-maskable-512.png` shipped with `@deepseek-ai/dsh-web-frontend`. Verified: build and `apksigner verify`, APK structure via `aapt2 dump badging`, and the adaptation layer in Chrome at three Magic V3 screen sizes (353×792, 718×781, 781×718 dp) with DOM measurements — no horizontal overflow, theme detected correctly. Not run on a physical device (no KVM/emulator on the VPS). Published: `https://x1o.ru/android/dsh-1.0.0.apk`, install page `https://x1o.ru/dsh-app.html`.

## 2026-12-07 — dsh-autorouter приведён к боевой версии x1o.ru / synced with the x1o.ru deployment

RU: пакет `dsh-autorouter` приведён в полное соответствие с версией, которая работает на x1o.ru (профиль `web`): все четыре файла (`index.js`, `package.json`, `cordis.patch.yml`, `README.md`) совпадают байт-в-байт, sha256 сверены. Главное содержательное отличие — анализ запроса теперь отсекает служебный рантайм-контекст, который DSH дописывает к сообщению (`Current runtime context` / `Текущий рантайм-контекст`): раньше слова из блока памяти («параллельно», «архитектура») могли ложно включить сложный маршрут или API, теперь длина и маркеры считаются только по существу запроса. Документация — единый двуязычный `README.md` (RU/EN) вместо пары `README.md` + `README.ru.md`, поэтому отдельный русский файл удалён. Логика проверена локально: базовый запрос 51 симв. и он же с контекстом дают одинаковые флаги `complex`/`parallel`; запрос 6 100 симв. считается полностью, без обрезки.

EN: the `dsh-autorouter` package now matches the version running on x1o.ru (profile `web`) exactly: all four files (`index.js`, `package.json`, `cordis.patch.yml`, `README.md`) are byte-identical and sha256-verified. The substantive difference is that request analysis now strips the service runtime context that DSH appends to a message (`Current runtime context` / `Текущий рантайм-контекст`): previously words from the memory block ("parallel", "architecture") could falsely trigger the deep route or the API route; now length and markers are computed from the actual request only. Documentation is a single bilingual `README.md` (RU/EN) instead of `README.md` + `README.ru.md`, so the separate Russian file is removed. Logic verified locally: a 51-char prompt and the same prompt with context yield identical `complex`/`parallel` flags; a 6,100-char prompt is measured in full, without truncation.

## 2026-12-04 — Состав репозитория сокращён / Repository scope reduced

RU: по требованию владельца из репозитория удалены пять пакетов вместе со страницами документации, схемами и релизом v1.0.0; упоминания убраны из README, docs, CHANGELOG и истории коммитов. Оставшиеся 20 пакетов не затронуты.

EN: by the owner's request five packages are removed together with their documentation pages, diagrams and the v1.0.0 release; mentions are dropped from README, docs, CHANGELOG and the commit history. The remaining 20 packages are untouched.

## 2026-12-04 — dsh-autorouter: пакет переименован / package renamed

RU: пакет `dsh-x1o-autorouter` переименован в `dsh-autorouter`, чтобы имя не привязывалось к конкретной инсталляции. Провайдер остаётся `autorouter` (модель `auto`), поведение и настройки не менялись; журнал переехал в `/var/log/dsh-autorouter.log`. Внутри пакета обновлены `name`, идентификатор строки бандла (`dsh-autorouter`), экспортируемое имя плагина и ссылки в документации.

EN: the `dsh-x1o-autorouter` package is renamed to `dsh-autorouter` so the name is not tied to one installation. The provider stays `autorouter` (model `auto`) and behaviour/configuration are unchanged; the log moved to `/var/log/dsh-autorouter.log`. Inside the package the `name`, the bundle row id (`dsh-autorouter`), the exported plugin name and documentation links were updated.
## 2026-12-04 — dsh-x1o-autorouter: провайдер AutoRouter с маршрутизацией по длине и failover web→API / AutoRouter provider with length-based routing and web→API failover

RU: новый пакет `packages/dsh-x1o-autorouter` регистрирует виртуальный провайдер `autorouter` (модель `auto`): под каждый запрос выбирается самый дешёвый достаточный маршрут — короткое и простое идёт в `deepseek-web/deepseek-chat`, длинное (≥ 6 000 символов), сложное по маркерам или с ≥ 3 блоками кода — в `deepseek-web/deepseek-reasoner`, а параллельные задачи и промпты длиннее 40 000 символов — сразу в `deepseek-official/deepseek-flash`. Если веб-маршрут отвечает ошибкой `AUTH`/`QUOTA`/`TIMEOUT`, запрос автоматически переигрывается на API-маршруте и задача продолжается без подтверждений; пока не пришёл первый содержательный чанк, отказ не виден пользователю. Плагин не трогает ядро: адаптер регистрируется публичным `ctx.llm.registerAdapter()`, делегирование идёт через `ctx.llm.stream()`, настройки — в `cordis.patch.yml` профиля, `engines.dsh` объявлен. Каждое решение пишется в журнал (`route=… chars=… reason=…`, `FAILOVER … code=…`). Проверено тремя запросами и отдельным тестом отказа: 242 симв. → chat, 7 218 → reasoner, 46 189 → API, при мёртвом веб-токене → `FAILOVER … code=AUTH` и ответ за 1 с. Документация двуязычная (README.md и README.ru.md, схемы Mermaid).

EN: a new `packages/dsh-x1o-autorouter` package registers the virtual `autorouter` provider (model `auto`): every request picks the cheapest adequate route — short simple prompts go to `deepseek-web/deepseek-chat`, long (≥ 6,000 characters), marker-complex or ≥ 3-code-fence prompts to `deepseek-web/deepseek-reasoner`, while parallel tasks and prompts over 40,000 characters go straight to `deepseek-official/deepseek-flash`. When the web route answers `AUTH`/`QUOTA`/`TIMEOUT`, the request is transparently replayed on the API route and the task continues without confirmation; until the first content chunk arrives the failure stays invisible to the user. The plugin never touches the core: the adapter registers through the public `ctx.llm.registerAdapter()`, delegation uses `ctx.llm.stream()`, settings live in the profile `cordis.patch.yml`, and `engines.dsh` is declared. Every decision is logged (`route=… chars=… reason=…`, `FAILOVER … code=…`). Verified with three requests plus a dedicated failure test: 242 chars → chat, 7,218 → reasoner, 46,189 → API, and with a dead web token → `FAILOVER … code=AUTH` with an answer in 1 s. Documentation is bilingual (README.md and README.ru.md, Mermaid diagrams).
## 2026-11-16 — Промт лечения изоляции профиля / Profile isolation healing prompt

RU: добавлен готовый промт для новой сессии DSH — `packages/dsh-profile-doctor/prompts/heal-profile-isolation.md` (и EN-версия). Полный вариант ведёт агента по шагам: свежий crash-лог → проверка профиля доктором → бэкап четырёх файлов → `--fix` → перезапуск и подтверждение пяти [OK]; в промте зафиксированы инвариант (нет копий `@deepseek-ai/*` в профиле, нет `compatibility.json`, нет выведенных бандлов, `engines.dsh` у сторонних плагинов), ограничения (не трогать ядро, не запускать pnpm внутри установки, не удалять сессии, не выдавать исключения без разрешения) и критерии готовности. Короткая версия — одна строка для быстрых случаев.

EN: added a ready-to-paste prompt for a fresh DSH session — `packages/dsh-profile-doctor/prompts/heal-profile-isolation.en.md` (plus the RU version). The full variant walks an agent through: newest crash log → profile check with the doctor → backup of four files → `--fix` → restart and confirmation of five [OK] checks; the prompt states the invariant (no `@deepseek-ai/*` copies in the profile, no `compatibility.json`, no retired bundles, `engines.dsh` on third-party plugins), the constraints (never touch the core, never run pnpm inside the installation, never delete sessions, never grant exemptions without permission) and the completion criteria. A one-line variant covers quick cases.

## 2026-11-16 — dsh-profile-doctor: профиль отделён от ядра

RU: после обновления приложения до 0.2.2-rc.3 старт падал с `1 required plugin did not activate`: в профиле лежали собственные копии официальных пакетов (`@deepseek-ai/dsh-session@0.2.2-rc.1`), а модули профиля резолвятся раньше модулей установки — обновлённое ядро получило старую `dsh-session`, отключило её как несовместимую, сервис `sessions` не поднялся, и обязательный `agent-loop` не активировался. Разбор загрузчика `dsh-app-boot` подтвердил механизм: `prepareProfileEntries` отключает ряд с невыполненными `engines.dsh`/`peerDependencies` (если нет исключения в `compatibility.json`), а `runtime resolution` отдаёт приоритет `node_modules` профиля. Профиль приведён к инварианту: официальные пакеты удалены из `dependencies` и из `node_modules` (16 официальных бандлов резолвятся из установки), файл `compatibility.json` с 70 устаревшими исключениями удалён, сторонним плагинам добавлен `engines.dsh` — несовместимое ядро теперь отключает плагин, а не роняет DSH. Новый пакет `dsh-profile-doctor` проверяет и починяет это состояние (`run-doctor.cmd`, ключ `--fix`), правило внесено в `AGENTS.md` (пункт 3a), двуязычная документация — `packages/dsh-profile-doctor/README*.md` и `docs/{ru,en}/profile-isolation.md`.

EN: after the app updated to 0.2.2-rc.3 startup failed with `1 required plugin did not activate`: the profile still held its own copies of official packages (`@deepseek-ai/dsh-session@0.2.2-rc.1`), and profile modules resolve before installation modules — the updated core got the old `dsh-session`, disabled it as incompatible, the `sessions` service never came up, and the required `agent-loop` could not activate. Reading `dsh-app-boot` confirmed the mechanism: `prepareProfileEntries` disables a row whose `engines.dsh`/`peerDependencies` are unmet (unless `compatibility.json` grants an exemption), and runtime resolution prefers the profile's `node_modules`. The profile now follows the invariant: official packages are removed from `dependencies` and `node_modules` (all 16 official bundles resolve from the installation), the `compatibility.json` file with 70 stale exemptions is gone, and third-party plugins declare `engines.dsh` so an incompatible core disables them instead of crashing DSH. The new `dsh-profile-doctor` package checks and repairs that state (`run-doctor.cmd`, `--fix`), the rule is recorded in `AGENTS.md` (item 3a), and bilingual docs live in `packages/dsh-profile-doctor/README*.md` plus `docs/{ru,en}/profile-isolation.md`.

## 2026-11-11 — Глобальное правило: учитывать ссылки для скачивания из переписок проекта

RU: ссылки на скачивание в переписке (Яндекс.Диск, disk.360, Sarex и аналоги) признаны полноправными исходными материалами проекта: собираются в границах изучаемого проекта и периода, каждая ссылка отрабатывается (скачать, изучить, зафиксировать дату/версию), битые/недоступные фиксируются явно, материалы сверяются с локальными копиями (берётся свежая версия), скачанное хранится с пометкой источника. Правило внесено в `AGENTS.md` (RU/EN, разделы 2) и описано на страницах `docs/{ru,en}/correspondence-links-rule.md`; локальная копия — `~/.dsh/AGENTS.md`.

EN: download links in correspondence (Yandex.Disk, disk.360, Sarex, alike) are now first-class project source materials: collected within the studied project and period, every link processed (downloaded, reviewed, date/version recorded), broken/inaccessible links recorded explicitly, materials reconciled with local copies (freshest wins), downloads stored with a source note. Added to `AGENTS.md` (RU/EN, section 2) and documented in `docs/{ru,en}/correspondence-links-rule.md`.

## 2026-11-10 — mcp-apps-universal: универсальный MCP-соединитель приложений Windows

RU: собран инвентарь всех установленных приложений (144 позиции из реестра + AppxStore + каталоги). Первая волна подключения готовых MCP: Office COM (Word/Excel/PPT/Outlook — запись в ОТКРЫТЫЕ документы, pywin32/fastmcp), Excel без Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge с autostart headless), Microsoft SQL Server (pymssql, TCP+логин/пароль, LocalDB — отложено до SQL-логина). Каждый сервер запускается из собственного venv в `~/.dsh/venvs/app-*`, клон репозитория — `~/.dsh/apps-mcp`, не из ядра dsh. Клонируются с GitHub и деплоятся в venv: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Двуязычный README пакета, docs/ru/en, схемы, строка в README и CHANGELOG. Вторая волна (backlog): Yandex Disk (готовый — Antiloop-git 5★), Obsidian (готовый — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR; пустые — alert в профиль.

EN: collected an inventory of all installed apps (144 registry entries + AppxStore + catalogs). First wave connects ready-made MCP: Office COM (Word/Excel/PPT/Outlook — writes into OPEN documents, pywin32/fastmcp), Excel without Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge with headless autostart), Microsoft SQL Server (pymssql, TCP + login/password, LocalDB — deferred until a SQL login exists). Each server runs from a private venv under `~/.dsh/venvs/app-*`, repo clone under `~/.dsh/apps-mcp`, outside the dsh core. Cloned from GitHub and deployed into venvs: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Bilingual package README, docs/ru/en pages, rows in root README and CHANGELOG. Next wave (backlog): Yandex Disk (ready — Antiloop-git 5★), Obsidian (ready — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR — pending wave 2.

## 2026-11-10 — mcp-apps-universal: универсальный MCP-соединитель приложений Windows

RU: собран инвентарь всех установленных приложений (144 позиции из реестра + AppxStore + каталоги). Первая волна подключения готовых MCP: Office COM (Word/Excel/PPT/Outlook — запись в ОТКРЫТЫЕ документы, pywin32/fastmcp), Excel без Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge с autostart headless), Microsoft SQL Server (pymssql, TCP+логин/пароль, LocalDB — отложено до SQL-логина). Каждый сервер запускается из собственного venv в `~/.dsh/venvs/app-*`, клон репозитория — `~/.dsh/apps-mcp`, не из ядра dsh. Клонируются с GitHub и деплоятся в venv: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Двуязычный README пакета, docs/ru/en, схемы, строка в README и CHANGELOG. Вторая волна (backlog): Yandex Disk (готовый — Antiloop-git 5★), Obsidian (готовый — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR; пустые — alert в профиль.

EN: collected an inventory of all installed apps (144 registry entries + AppxStore + catalogs). First wave connects ready-made MCP: Office COM (Word/Excel/PPT/Outlook — writes into OPEN documents, pywin32/fastmcp), Excel without Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge with headless autostart), Microsoft SQL Server (pymssql, TCP + login/password, LocalDB — deferred until a SQL login exists). Each server runs from a private venv under `~/.dsh/venvs/app-*`, repo clone under `~/.dsh/apps-mcp`, outside the dsh core. Cloned from GitHub and deployed into venvs: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Bilingual package README, docs/ru/en pages, rows in root README and CHANGELOG. Next wave (backlog): Yandex Disk (ready — Antiloop-git 5★), Obsidian (ready — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR — pending wave 2.

## 2026-11-10 — mcp-apps-universal: универсальный MCP-соединитель приложений Windows

RU: собран инвентарь всех установленных приложений (144 позиции из реестра + AppxStore + каталоги). Первая волна подключения готовых MCP: Office COM (Word/Excel/PPT/Outlook — запись в ОТКРЫТЫЕ документы, pywin32/fastmcp), Excel без Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge с autostart headless), Microsoft SQL Server (pymssql, TCP+логин/пароль, LocalDB — отложено до SQL-логина). Каждый сервер запускается из собственного venv в `~/.dsh/venvs/app-*`, клон репозитория — `~/.dsh/apps-mcp`, не из ядра dsh. Клонируются с GitHub и деплоятся в venv: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Двуязычный README пакета, docs/ru/en, схемы, строка в README и CHANGELOG. Вторая волна (backlog): Yandex Disk (готовый — Antiloop-git 5★), Obsidian (готовый — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR; пустые — alert в профиль.

EN: collected an inventory of all installed apps (144 registry entries + AppxStore + catalogs). First wave connects ready-made MCP: Office COM (Word/Excel/PPT/Outlook — writes into OPEN documents, pywin32/fastmcp), Excel without Microsoft Excel (openpyxl), GIMP 3 (Script-Fu bridge with headless autostart), Microsoft SQL Server (pymssql, TCP + login/password, LocalDB — deferred until a SQL login exists). Each server runs from a private venv under `~/.dsh/venvs/app-*`, repo clone under `~/.dsh/apps-mcp`, outside the dsh core. Cloned from GitHub and deployed into venvs: OfficeMCP (131★), excel-mcp-server haris-musa (4.3k★), GimpMCP SavithOnline, mssql_mcp_server RichardHan (404★). Bilingual package README, docs/ru/en pages, rows in root README and CHANGELOG. Next wave (backlog): Yandex Disk (ready — Antiloop-git 5★), Obsidian (ready — pvliesdonk 38★), Chrome-devtools/Microsoft Edge, SketchUp, Navisworks, Foxit/PDF, WinRAR — pending wave 2.

## 2026-11-10 — dsh-composer-alt-enter: Alt+Enter как перенос строки

RU: новый микро-плагин `dsh-composer-alt-enter` — в композере чата Alt+Enter вставляет перенос строки, обычный Enter продолжает отправлять, Shift+Enter тоже переносит (встроенно). DSH сознательно не занимает Alt+Enter (отдаёт application shortcuts), прежняя owner-less клавиша теперь занята: capture-фаза keydown, цель — активный Lexical-редактор композера, вставка через официальный `inputActions.insertText` (undoable), fallback `execCommand('insertLineBreak')`; событие гасится до Lexical — двойных переносов и ложных отправок нет. IME-составление и repeat перехват не трогают; меню команд (/) сохраняет свой arbitration. Двуязычный README пакета, docs-страницы, строка в таблицах корневого README.

EN: new `dsh-composer-alt-enter` micro-package — in the chat composer Alt+Enter inserts a line break, plain Enter keeps submitting, Shift+Enter also breaks the line (built-in). DSH deliberately leaves Alt+Enter to application shortcuts; the owner-less key is now claimed: keydown capture phase, target — the active Lexical editor, insertion through the official `inputActions.insertText` (undoable) with an `execCommand('insertLineBreak')` fallback; the event is swallowed before Lexical reacts — no double breaks, no accidental sends. IME composition and key repeat stay untouched; the command menu ( / ) keeps its arbitration. Bilingual package README, docs pages, a row in the root README tables.

## 2026-11-09 — перестройка комплекта под Ubuntu и Linux-гайд

RU: по явному требованию пользователя из репозитория удалены пакеты `dsh-approval-remember`, `dsh-mobile-spike`, `dsh-mobile`, `mcp-kot`, `claude-bridge` вместе со страницами `docs/ru`/`docs/en`; строки и ссылки убраны из корневого README, исторические записи CHANGELOG сохранены. Добавлен двуязычный гайд `docs/{ru,en}/linux-install.md`: установка комплекта на Ubuntu через `pnpm add file:`, Linux-пути MCP-серверов (`/usr/bin/python3`, venv `bin/python`) в слое профиля — патчи cordis заменяют config строки целиком, переопределения повторяют полный конфиг; векторная база `~dsh`-профильной памяти и новые workspace по умолчанию размещаются на 1TB NVMe (`/srv/apps/dsh`).

EN: by the user's explicit request the packages `dsh-approval-remember`, `dsh-mobile-spike`, `dsh-mobile`, `mcp-kot`, `claude-bridge` are removed from the repository together with their `docs/ru`/`docs/en` pages; rows and links are dropped from the root README, historical CHANGELOG entries stay. A bilingual guide `docs/{ru,en}/linux-install.md` describes installing the kit on Ubuntu via `pnpm add file:`, the Linux MCP server paths (`/usr/bin/python3`, venv `bin/python`) in the profile layer — cordis patches replace a row's whole config, overrides restate the full configuration; the memory vector store and new workspaces default to the 1TB NVMe (`/srv/apps/dsh`).

## 2026-11-09 — dsh-memory-hub: общий контекст всех чатов и workspace

RU: новый пакет `dsh-memory-hub` — общая память всех чатов и workspace внутри профиля DSH. Каждый ход всех сессий автоматически попадает в SQLite-хранилище (`~/.dsh/memory/ctxdb.sqlite`, WAL: запросы, ответы, пары задача+решение); recall — гибрид косинуса hashed-TF-IDF (4096-d) и лексического покрытия с бонусом своего workspace и затуханием свежести; подстановка в контекст — урезанный runtime-контекст (≤900 символов) и только при попадании — иначе ноль токенов. Повторяющиеся формулировки (2+ раза) минируются в авто-рутины с последним решением и подставляются блоком `<routine>`; fuzzy-матчер — слово/префикс≥5/корень≥4. Добавлены профиль стиля автора (tool `memory_style`), недельный причинно-следственный анализ (графа зависимостей, мосты workspace, решения против результатов, цели и незавершённые ходы, рекомендации → Obsidian `Аналитика/` и `memory_analyze`), Obsidian-синхронизация (Facts/Tasks/Routines пишутся автоматически, заметки с `memory-hub: fact` индексируются обратно) и интерфейс для человека: информер под композером и вкладка-дашборд `🧠 Память` в правой боковой панели (чанки, рутины, подстановки, экономия токенов, кнопки запуска). Инструменты: `memory_search`, `memory_save`, `memory_routines` (approve/forget по подтверждению), `memory_analyze`, `memory_style`. Двуязычный README пакета, страницы `docs/ru`/`docs/en`, схемы `assets/dsh-memory-hub-architecture-{ru,en}.svg`, строки и Mermaid-ветки в корневом README. Хранилище и vault — вне ядра dsh и переживают обновления.

EN: new `dsh-memory-hub` package — shared memory of all chats and workspaces inside the DSH profile. Every turn of every session lands in an SQLite store (`~/.dsh/memory/ctxdb.sqlite`, WAL: requests, answers, task+solution pairs); recall is a hybrid of hashed-TF-IDF cosine (4096-d) and lexical coverage with an own-workspace bonus and freshness decay; the injection is a capped runtime context (≤900 chars) only on a hit — otherwise zero tokens. Repeated phrasings (2+ times) are mined into auto-routines carrying the last solution and served as a `<routine>` block; the fuzzy matcher is word/prefix≥5/root≥4. Added the author's style profile (`memory_style`), the weekly causal analysis (dependency graph, workspace bridges, decisions vs results, goals and unfinished turns, recommendations → Obsidian `Аналитика/` and `memory_analyze`), Obsidian sync (Facts/Tasks/Routines written automatically; notes with `memory-hub: fact` are indexed back) and a human-facing UI: an informer under the composer and a `🧠 Memory` dashboard tab in the right sidebar (chunks, routines, injections, token savings, run buttons). Tools: `memory_search`, `memory_save`, `memory_routines` (approve/forget on user confirmation), `memory_analyze`, `memory_style`. Bilingual package README, `docs/ru`/`docs/en` pages, diagrams `assets/dsh-memory-hub-architecture-{ru,en}.svg`, rows and Mermaid branches in the root README. Storage and vault live outside the dsh core and survive updates.

## 2026-11-09 — mcp-github-universal: универсальный доступ к GitHub по MCP

RU: новый пакет `mcp-github-universal` — один бандл подключает к DSH два MCP-сервера и делает GitHub доступным «под ключ». Облачная часть — официальный удалённый GitHub MCP Server (`api.githubcopilot.com/mcp/x/all`, все toolsets; `Authorization` собирается из `GITHUB_PERSONAL_ACCESS_TOKEN` через `!!js`, токен в пакете не хранится); локальная — `mcp-server-git` в venv `~/.dsh/venvs/mcp-git` (путь python разрешается через `dshHomePath`). Поведение деликатное: `failOnStartupError` — false у github-части (без токена DSH стартует, инструменты появятся позже), true у git-сервера; reconnect 0,5 с → 30 с, до 10 попыток; таймаут вызовов — 120 с. Проверено: `mcp__github__get_me` возвращает аккаунт владельца токена, инструменты `mcp__git__*` регистрируются и отвечают. Двуязычный README пакета, страницы `docs/ru` и `docs/en`, схемы `assets/mcp-github-universal-architecture-{ru,en}.svg`, строки в таблицах корневого README и новые ветки в обеих Mermaid-схемах. По пути задокументировали ловушку fine-grained PAT: запись в репозиторий открывается только через *Repository permissions → Contents → Read and write* (правка сохраняется кнопкой *Update token*, строку токена перевыпускать не нужно). Глобальное правило публикации расширено: теперь оно покрывает настройки и правила — включая созданные ранее, которые дополняются в репозитории (backfill).

EN: new `mcp-github-universal` package — one bundle wires two MCP servers to DSH and makes GitHub available out of the box. The cloud part is the official remote GitHub MCP Server (`api.githubcopilot.com/mcp/x/all`, all toolsets; the `Authorization` header is assembled from `GITHUB_PERSONAL_ACCESS_TOKEN` via `!!js`, the token never sits in the package); the local part is `mcp-server-git` in the `~/.dsh/venvs/mcp-git` venv (the python path resolves through `dshHomePath`). Behaviour stays polite: `failOnStartupError` — false on the GitHub part (without a token DSH still boots and the tools appear later), true on the git server; reconnect 0.5 s → 30 s, up to 10 attempts; tool-call timeout 120 s. Verified: `mcp__github__get_me` returns the token owner's account, the `mcp__git__*` tools register and answer. Bilingual package README, `docs/ru` and `docs/en` pages, diagrams `assets/mcp-github-universal-architecture-{ru,en}.svg`, rows in the root README tables and new branches in both Mermaid charts. Along the way we documented the fine-grained PAT pitfall: repository write access only opens via *Repository permissions → Contents → Read and write* (persisted with the *Update token* button). The global publishing rule is extended accordingly: it now covers settings and rules — including previously created ones, which are backfilled into the repository.

## 2026-10-30 — claude-bridge: проверка после перезагрузки

RU: `claude-bridge` получил автопроверку `tools/post-restart-check.ps1` и флаг `install.ps1 -WithCheck`. После входа в систему (через 2 и 10 минут) задача проверяет процесс DSH, `/health` моста, состояние задачи «Claude Bridge», маршрут в профиле, разбор YAML через `js-yaml` и делает настоящий запрос через мост. Отчёт пишется в `%USERPROFILE%\.dsh\reports\`, итог виден в `LastTaskResult`, при наличии `CLAUDE_BRIDGE_CHAT_ID` и токена приходит уведомление в Telegram. Попутно исправлено: установщик больше не путает путь профиля с флагом `-ProfilePatch` (в PowerShell регистр не различается), тело тестового запроса отправляется в UTF-8 — иначе кириллица превращалась в «?».

EN: `claude-bridge` gained `tools/post-restart-check.ps1` and the `install.ps1 -WithCheck` flag. After logon (2 and 10 minutes later) the task verifies the DSH process, bridge `/health`, the `Claude Bridge` task state, the route in the profile, YAML parsing through `js-yaml`, and sends a real prompt through the bridge. Reports go to `%USERPROFILE%\.dsh\reports\`, the verdict is surfaced in `LastTaskResult`, and a Telegram note is sent when `CLAUDE_BRIDGE_CHAT_ID` and the token exist. Also fixed: the installer no longer collides the profile path with the `-ProfilePatch` switch (PowerShell is case-insensitive), and the probe body is sent as UTF-8 — Cyrillic used to arrive as question marks.

## 2026-10-30 — claude-bridge

RU: новый пакет `claude-bridge` — подписка Claude Pro/Max внутри DSH. Локальный эндпоинт в формате Anthropic Messages (`/v1/messages`, обычный ответ и SSE, `/v1/models`, `/health`) выполняет запросы через `claude` CLI, у которого уже есть OAuth подписки. Маршрут регистрируется в `llm-pi-ai` (`api: anthropic-messages`, `baseURL: http://127.0.0.1:8790`), установщик `install.ps1` ставит задачу автозапуска, ждёт `/health` и патчит профиль с резервной копией. Ограничения честно описаны: инструменты DSH через мост недоступны, счётчик токенов нулевой. Двуязычный README, страницы `docs/ru` и `docs/en`, схема `assets/claude-bridge-architecture-{ru,en}.svg`.

EN: new `claude-bridge` package — a Claude Pro/Max subscription inside DSH. A loopback Anthropic Messages endpoint (`/v1/messages` with plain and SSE replies, `/v1/models`, `/health`) executes requests through the `claude` CLI that already holds the subscription OAuth. The route is registered in `llm-pi-ai` (`api: anthropic-messages`, `baseURL: http://127.0.0.1:8790`); `install.ps1` registers the autostart task, waits for `/health` and patches the profile with a backup. Limitations are stated plainly: DSH tools are unavailable through the bridge and token counters read zero. Bilingual README, `docs/ru` and `docs/en` pages, diagram `assets/claude-bridge-architecture-{ru,en}.svg`.

## 2026-10-30 — dsh-sync: синхронизация истории сессий

RU: новый пакет `dsh-sync` — двусторонняя синхронизация истории сессий DSH между Windows-установкой и Linux-инстансом. Переносятся логи сессий и вложения; вызовов моделей нет, токены не тратятся. Ключевая часть — `convert.js`: DSH требует абсолютный `cwd` для своей платформы, поэтому конвертер правит только строку заголовка через карту путей и перепаковывает zstd (первый кадр — заголовок, дальше события без изменений). Оркестратор `sync-dsh-sessions.ps1` считает sha256 обеих сторон, выбирает push/pull, разрешает конфликты по времени с бэкапом, ведёт `state.json` и `sync.log`. Скрипты параметризованы: домашний каталог берётся из `USERPROFILE`, SSH-алиас — из `DSH_SYNC_SSH` (по умолчанию `debian17-root`). Двуязычный README, страницы `docs/ru/dsh-sync.md` и `docs/en/dsh-sync.md`, схемы `assets/dsh-sync-architecture-{ru,en}.svg`, запись в таблице README. Проверено: `node --check`, паритет конвертера с рабочей копией, `-DryRun` проходит.

EN: new `dsh-sync` package — two-way sync of DSH session history between a Windows install and a Linux instance. Session logs and attachments are transferred; no model calls, so no tokens are spent. The core is `convert.js`: DSH requires an absolute `cwd` for its own platform, so the converter rewrites only the header line through a path map and re-frames zstd (first frame is the header, then untouched events). The `sync-dsh-sessions.ps1` orchestrator hashes both sides with sha256, chooses push/pull, resolves conflicts by modification time with backups, and maintains `state.json` and `sync.log`. Scripts are parameterised: the home directory comes from `USERPROFILE`, the SSH alias from `DSH_SYNC_SSH` (default `debian17-root`). Bilingual README, pages `docs/ru/dsh-sync.md` and `docs/en/dsh-sync.md`, diagrams `assets/dsh-sync-architecture-{ru,en}.svg`, a row in the README table. Verified: `node --check`, converter parity with the working copy, `-DryRun` passes.

## 2026-10-30 — dsh-mobile: статус и сверка с рабочей связкой

RU: проверено, что все ранее созданные плагины опубликованы (9 пакетов). Найдено расхождение по `dsh-mobile`: в репозитории ранний in-house прототип **0.1.0** (LAN-шлюз `:3081`, pairing, SSE, PWA), а в эксплуатации — **одноимённый upstream** [`saya-ch/dsh-mobile`](https://github.com/saya-ch/dsh-mobile) **0.6.16** (Apache-2.0): другой шлюз, FRP-туннель, Caddy, Android-приложение `io.github.sayach.dshmobile` 0.6.7. Имя пакета совпадает, поэтому `npm i dsh-mobile` притягивает upstream. Добавлены предупреждение в README пакета (RU/EN), страницы `docs/ru/dsh-mobile.md` и `docs/en/dsh-mobile.md`, схемы `assets/dsh-mobile-relationship-{ru,en}.svg`, уточнена строка в корневом README.

EN: verified that every previously created plugin is published (9 packages). Found a `dsh-mobile` divergence: the repository holds an early in-house prototype **0.1.0** (LAN gateway `:3081`, pairing, SSE, PWA), while production runs the **same-name upstream** [`saya-ch/dsh-mobile`](https://github.com/saya-ch/dsh-mobile) **0.6.16** (Apache-2.0): a different gateway, an FRP funnel, Caddy and the Android app `io.github.sayach.dshmobile` 0.6.7. The name collides, so `npm i dsh-mobile` pulls upstream. Added a warning to the package README (RU/EN), pages `docs/ru/dsh-mobile.md` and `docs/en/dsh-mobile.md`, diagrams `assets/dsh-mobile-relationship-{ru,en}.svg`, and clarified the root README row.

## 2026-10-30 — документация dsh-approval-remember и dsh-mobile-spike

RU: закрыты пробелы в оформлении. Оба пакета теперь есть в таблицах README (RU и EN), получили двуязычные страницы `docs/ru` и `docs/en` со схемами; для `dsh-mobile-spike` добавлены SVG-схемы жизненного цикла на двух языках. Раньше пакеты существовали в репозитории, но отсутствовали в оглавлении и документации.

EN: documentation gaps closed. Both packages are now listed in the README tables (RU and EN) and have bilingual pages under `docs/ru` and `docs/en` with diagrams; `dsh-mobile-spike` gained lifecycle SVG diagrams in both languages. Previously these packages existed in the repository but were missing from the index and the documentation.

## 2026-10-29 — mcp-cua и mcp-kot

RU: два новых пакета. `mcp-cua` даёт агенту DSH computer use на Windows (26 инструментов по умолчанию, 56 с `--all`), `mcp-kot` соединяет чат DSH с агентом Kot в OpenClaw. Двуязычные README, страницы в `docs/ru` и `docs/en`, схемы в `assets`.

EN: two new packages. `mcp-cua` brings computer use to DSH on Windows (26 tools by default, 56 with `--all`), `mcp-kot` links a DSH chat to the Kot agent in OpenClaw. Bilingual READMEs, pages under `docs/ru` and `docs/en`, diagrams in `assets`.

All notable changes to this repository are documented here.
Формат — по [Keep a Changelog](https://keepachangelog.com/), версии — по SemVer.

## [1.4.1] — 2026-10-29

### RU

- dsh-mobile: исправлен дубликат нижней панели вопроса/подтверждения — повторный клик
  по кнопке статуса больше не открывает вторую панель.
- README: добавлен раздел о полном проекте (отдельный репозиторий `rukazax/dsh-mobile`:
  PWA, Android-обёртка, PDF-инструкция, отчёты о проверках).
- Состав репозитория: в таблицу пакетов добавлен dsh-mobile.

### EN

- dsh-mobile: fixed a duplicated approval/question bottom sheet — a second click on the
  status button no longer stacks another sheet.
- README: added a section about the complete project (separate `rukazax/dsh-mobile`
  repository: PWA, Android wrapper, PDF manual, verification reports).
- Repository index: added dsh-mobile to the package table.

## [1.4.0] — 2026-10-29

### RU

- dsh-approval-remember **1.1.0**: галочка «Запомнить выбор» заменена на кнопку **«Разрешать всегда»**.
  Нажатие разрешает текущий запрос и запоминает правило для этого и подобных сценариев (нормализованный
  заголовок: пути/URL/числа/кавычки не влияют на совпадение). Обновлены README, скриншот, миграция старых правил.

### EN

- dsh-approval-remember **1.1.0**: the "Remember choice" checkbox is replaced by an **"Always allow"** button.
  It approves the current request and stores the rule for this and similar scenarios (normalized headline:
  paths/URLs/numbers/quotes do not affect matching). README, screenshot and legacy-rule migration updated.

## [1.3.0] — 2026-10-29

### RU

- **Добавлен** dsh-approval-remember — клиентский плагин DSH: галочка «Запомнить выбор» в строке кнопок
  окна подтверждения (правее «Отклонить» и «Разрешить один раз»). Запомненный выбор авто-подтверждает
  одинаковые запросы; хранение — localStorage, управление — window.__dshApprovalRemember.
- Скриншот панели, двуязычный README (RU/EN), установка/управление/безопасность.

### EN

- **Added** dsh-approval-remember — DSH client plugin: "Remember choice" checkbox in the approval prompt
  button row (right of "Reject" and "Allow once"). Remembered choices auto-approve identical requests;
  stored in localStorage and managed via window.__dshApprovalRemember.
- Panel screenshot, bilingual README (RU/EN), install/management/security notes.

## [1.2.0] — 2026-10-29

### RU

- **Добавлен** dsh-mobile — удалённое управление DSH с телефона: LAN-шлюз :3081, pairing-коды и device-токены,
  SSE-поток событий, промпты/остановка/approvals, PWA без сборки (раскладные экраны), in-process мост к сессиям.
  Просмотр сессий с телефона не расходует токены.
- **Добавлен** dsh-mobile-spike — минимальный спайк DSH-плагина: loopback-маршрут, собственный HTTP-листенер,
  корректный dispose; пример структуры плагина.
- Двуязычные README (RU/EN), схемы архитектуры, скриншоты PWA, изображения в `assets/`.

### EN

- **Added** dsh-mobile — remote control of DSH from a phone: LAN gateway :3081, pairing codes and device tokens,
  SSE event stream, prompts/stop/approvals, build-free PWA (foldables), in-process session bridge.
  Viewing sessions from the phone costs no tokens.
- **Added** dsh-mobile-spike — a minimal DSH plugin spike: loopback route, own HTTP listener, clean dispose;
  a plugin-structure example.
- Bilingual README (RU/EN), architecture diagrams, PWA screenshots, images in `assets/`.

## [1.1.0] — 2026-10-29

### RU

- **Добавлены инструменты DSH** в `dsh-mcp-client`:
  - `dsh_restore_kimi_chats` — создание нативных DSH-сессий из восстановленных чатов Kimi;
  - `dsh_attach_sessions` — привязка существующих сессий к workspace через живой реестр (с валидацией хранилища)
    и очистка устаревших записей.
- **Восстановлены 5 чатов** в workspace «АМН»: «Учёт MAF», «Символ 4А — ежемесячный отчёт АМН»,
  «Остров 12.2 — ночной монитор почты и папки», «Символ 4А — отчёт», «Остров 12.2 — статус».
- Сессии записаны штатным провайдером DSH (zstd-кадры с контрольными суммами), реестр workspace обновлён live-API.

### EN

- **Added DSH tools** to `dsh-mcp-client`:
  - `dsh_restore_kimi_chats` — create native DSH sessions from restored Kimi chats;
  - `dsh_attach_sessions` — attach existing sessions to a workspace through the live registry (with persistence validation)
    and clean stale entries.
- **Restored 5 chats** into the «АМН» workspace: "Учёт MAF", "Символ 4А — ежемесячный отчёт АМН",
  "Остров 12.2 — ночной монитор почты и папки", "Символ 4А — отчёт", "Остров 12.2 — статус".
- Sessions are written by the native DSH provider (checksummed zstd frames) and the workspace registry is updated via live API.

## [1.0.0] — 2026-10-29

### RU

- **Добавлен** `dsh-mcp-client` — плагин DSH, клиент MCP: запускает MCP-серверы и регистрирует их инструменты
  как родные инструменты DSH (`<server>__<tool>`).
- **Добавлена** двуязычная документация (RU/EN), схемы Mermaid, изображения, правила публикации и безопасности.
- **Зафиксировано** глобальное правило: новые плагины публикуются автоматически, без отдельного запроса.

### EN

- **Added** `dsh-mcp-client` — DSH plugin, MCP client: spawns MCP servers and registers their tools as
  native DSH tools (`<server>__<tool>`).
- **Added** bilingual documentation (RU/EN), Mermaid diagrams, images, publishing and security rules.
- **Established** the global rule: new plugins are published automatically without a separate request.

