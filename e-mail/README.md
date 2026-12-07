# e-mail — IMAP-клиент рабочего пространства

Многoящичный IMAP-клиент для DSH: один управляющий чат настраивает и обрабатывает
почту во всех ящиках, а отдельные чаты-ящики получают узкий интерфейс «только свой ящик».

- **Без внешних зависимостей**: Python 3.11+ (проверено на 3.14), стандартная библиотека,
  `PyYAML` для конфигов.
- **Секреты только в KeePass** (`/root/ka_baza/rukazax.kdbx`), в файлах — лишь имя записи.
- **UID вместо sequence numbers**, `BODY.PEEK` при чтении: проверка почты не помечает письма
  прочитанными.
- **Локальный индекс SQLite**: инкрементальная проверка, поиск, сводки без повторной загрузки.
- **Профили ящиков**: каталог `mailboxes/<slug>/` = интерфейс для отдельного чата.

## Схема

```mermaid
flowchart LR
    C[Управляющий чат] --> M[mailctl]
    B[Чат-ящик<br/>mailboxes/slug] --> M
    M --> R[accounts.yaml<br/>без паролей]
    M --> K[KeePass<br/>пароли приложений]
    M --> I[(IMAP<br/>несколько серверов)]
    M --> S[(SQLite<br/>state/mailctl.sqlite3)]
    M --> P[Профили ящиков<br/>mailboxes/slug]
    M --> A[Вложения<br/>var/attachments]
```

## Быстрый старт

```bash
cd /root/deepseek_harness/e-mail

./mailctl doctor                    # окружение, KeePass, база, профили
./mailctl accounts list             # реестр ящиков
./mailctl accounts test --all       # живая проверка IMAP
./mailctl check --all               # что нового с прошлой проверки
```

Для работы из любого каталога установлен симлинк `/usr/local/bin/mailctl`:

```bash
mailctl accounts list
```

## Подключение нового ящика

Провайдеры определяются по домену: Яндекс, Mail.ru, Gmail, Outlook, `isk-areal.ru`.
Для остальных укажите `--imap-host` и `--smtp-host`.

```bash
# 1. Профиль аккаунта (пароля здесь нет)
./mailctl accounts add --email you@example.com --provider yandex

# 2. Пароль приложения — в KeePass, не в файл и не в чат
kdbx pass "..." >/dev/null   # убедиться, что запись ещё не создана
./mailctl accounts set-secret you-example-com --stdin
# вставьте пароль приложения и нажмите Enter

# 3. Проверка и карта папок
./mailctl accounts test you-example-com
./mailctl folders --account you-example-com --counts --save-map

# 4. Профиль ящика для чата
./mailctl mailbox init you-example-com --account you-example-com \
  --title "you@example.com" --purpose "Рабочая почта" --folders INBOX
./mailctl mailbox prompt you-example-com
```

> **Пароль приложения обязателен.** Mail.ru, Яндекс и Google не пускают IMAP по обычному
> паролю аккаунта. Пароль создаётся в настройках безопасности почты и хранится в KeePass.
> Если вход вернул `Application-specific password required` — это именно тот случай.

## Команды

### Аккаунты и папки

| Команда | Что делает |
|---|---|
| `mailctl accounts list` | список ящиков, статус секрета |
| `mailctl accounts show <slug>` | карточка аккаунта без пароля |
| `mailctl accounts add --email …` | добавить ящик по пресету провайдера |
| `mailctl accounts test <slug>` | живой IMAP-вход, папки, INBOX |
| `mailctl accounts test --all` | проверить все включённые ящики |
| `mailctl accounts set-secret <slug> --stdin` | записать пароль приложения в KeePass |
| `mailctl accounts discover` | найти почтовые логины в группе KeePass «Почта» |
| `mailctl folders --account <slug> --counts --save-map` | папки, роли, счётчики |

### Чтение и поиск

| Команда | Что делает |
|---|---|
| `mailctl list --account <slug> --limit 20` | последние письма |
| `mailctl list --mailbox <slug> --unread` | непрочитанные в ящике |
| `mailctl search --account <slug> "счёт" --since 30d` | поиск по тексту |
| `mailctl search --account <slug> --from "billing@" --subject "акт"` | фильтры |
| `mailctl read --account <slug> <uid>` | письмо целиком (text + вложения) |
| `mailctl read --mailbox <slug> <uid> --json` | машиночитаемый вывод |
| `mailctl thread --account <slug> <uid>` | переписка вокруг письма |
| `mailctl attachments --account <slug> <uid> --dir out` | сохранить вложения |

### Действия

| Команда | Что делает |
|---|---|
| `mailctl mark --account <slug> <uid> --seen` | пометить прочитанным |
| `mailctl mark … --flagged` | поставить флажок |
| `mailctl move … --to Archive` | переместить |
| `mailctl archive …` / `mailctl trash …` | в архив / корзину по роли папки |
| `mailctl check --account <slug>` | новая почта с прошлой проверки |
| `mailctl check --all` | все включённые ящики |
| `mailctl digest --since 24h` | сводка по локальному индексу |
| `mailctl process --mailbox <slug>` | правила ящика, dry-run |
| `mailctl process --mailbox <slug> --yes` | применить правила |
| `mailctl send …` | письмо (dry-run по умолчанию) |
| `mailctl send … --save-eml FILE` | сохранить .eml для отправки с другого хоста |
| `mailctl send … --yes` | отправить через SMTP, если порт доступен |

### Диагностика

| Команда | Что делает |
|---|---|
| `mailctl doctor` | окружение, секреты, база, профили |
| `mailctl doctor --accounts` | плюс живая проверка входов |
| `mailctl store stats` | локальный индекс и чекпойнты |
| `mailctl store search "…"` | поиск по кэшу |
| `python3 -m unittest discover -s tests -v` | тесты |

## Как работает `check`

Точка отсчёта — `UIDNEXT` папки на момент первой проверки. Дальше клиент забирает только
UID больше сохранённого; `UIDVALIDITY` проверяется, при смене — сброс.

- Первый `check` **не выгружает весь ящик**: устанавливает baseline.
- `--initial-days 7` — забрать последние 7 дней (полезно при первом знакомстве).
- `--limit 50` — за один раз показать 50 самых старых из накопившихся; остальные
  достанутся следующим `check` (чекпойнт двигается ровно на обработанные).
- `--peek` — посмотреть, не двигая чекпойнт.

```bash
./mailctl check --account amn-control-info --initial-days 2 --limit 20
./mailctl check --all --json
```

## Чаты-ящики

Один каталог `mailboxes/<slug>/` — один интерфейс:

```
mailboxes/amn-control-info/
├── AGENTS.md      # правила для чата, открытого в этом каталоге
├── PROMPT.md      # готовый промпт для нового чата
├── mailbox.yaml   # аккаунт, папки, правила
├── out/           # вложения и результаты
└── state/
```

Создать профиль и получить промпт:

```bash
./mailctl mailbox init amn-control-info --account amn-control-info \
  --title "АМН — контроль" --purpose "Переписка по проекту" --folders INBOX
./mailctl mailbox prompt amn-control-info
```

Промпт вставляется в новый чат DSH. Чат обязан работать с `--mailbox <slug>`; чужие
ящики для него закрыты на уровне инструкции и профиля. Управляющий чат в корне
workspace видит все ящики и отвечает за настройку.

### Пример профиля

```yaml
slug: amn-control-info
title: АМН — контроль (Символ 36,39,40)
account: amn-control-info
purpose: Контроль переписки АМН по проектам Донстроя
folders:
  - INBOX
rules:
  - name: Письма от подрядчиков — во флажок
    match:
      from: "@yeniguncons\\.ru$"
      has_attachments: true
    actions:
      - flag
      - mark_seen
```

Правила — только явные, обратимые действия. Удаление — лишь при `process --allow-delete`.
По умолчанию `process` работает в dry-run и печатает план.

## Секреты и безопасность

- Пароли приложений — в KeePass, запись `IMAP — <email>`; `accounts.yaml` хранит только
  `secret.entry`.
- `mailctl accounts set-secret` вызывает `tools/kdbx_put.py` под `/opt/kdbx-venv/bin/python`;
  пароль передаётся через stdin, не через argv, и не печатается.
- Письма и вложения — персональные данные: каталоги `state/`, `var/` и `mailboxes/*/out`
  создаются с правами `0700`.
- В репозиторий не попадают `var/`, `state/`, `mailboxes/*/state`, `mailboxes/*/out`,
  пароли и вложения.
- `mailctl` не печатает пароль ни в одном режиме, включая `--json` и `doctor`.

## Ограничения

- Нет IDLE/push: проверка — по расписанию или вручную (`check`).
- Нет OAuth2 для Gmail/Mail.ru: используется пароль приложения. OAuth2 можно добавить
  отдельным слоем, если появится потребность.
- Поиск по телу на сервере зависит от IMAP-провайдера; локальный индекс ищет только то,
  что уже попало в кэш.
- Очень большие ящики (30k+ писем) обрабатываются чекпойнтами, а не полной выгрузкой.
- **Исходящий SMTP с этого VPS заблокирован провайдером** (порты 465/587 не открываются).
  `send` собирает письмо и делает dry-run; для реальной отправки используйте
  `send --save-eml FILE` и отправьте файл с другого хоста, либо подключите релей/API.

## Файлы

```
e-mail/
├── mailctl                 # точка входа
├── mailclient/             # IMAP, MIME, SQLite, CLI, профили
├── accounts.yaml           # реестр ящиков (без паролей; локальный, не в git)
├── mailboxes/<slug>/       # интерфейсы чатов-ящиков (локальные, не в git)
├── state/                  # SQLite, чекпойнты (0700)
├── var/                    # вложения и кэш (0700)
├── tools/kdbx_put.py       # запись пароля в KeePass через stdin
├── tests/                  # unit-тесты
└── docs/                   # дополнительные инструкции
```

## English (short)

A dependency-light multi-account IMAP client for the DSH e-mail workspace. The control chat
configures accounts and processes all mailboxes; every chat opened under `mailboxes/<slug>/`
acts as a single-mailbox interface. Passwords live only in KeePass; message reads use
`BODY.PEEK` and UIDs; `check` is incremental via SQLite checkpoints. See the command tables
above; `mailctl --help` is the authoritative reference.
