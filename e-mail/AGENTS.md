# AGENTS.md — правила рабочего пространства `e-mail`

Это рабочее пространство — почтовый клиент и одновременно интерфейс к нескольким
почтовым ящикам. Прочитай этот файл целиком перед работой с почтой.

## Роли

| Роль | Где | Что можно |
|---|---|---|
| **Управляющий чат** | корень `e-mail/` | настраивать аккаунты, смотреть все ящики, запускать `check --all`, сводки, правила, отправку |
| **Чат-ящик** | `mailboxes/<slug>/` | работать **только** со своим ящиком через `--mailbox <slug>` |

Если ты открыт в каталоге `mailboxes/<slug>/` — ты чат-ящик. Не читай и не изменяй
другие ящики; это задача управляющего чата.

## Обязательный интерфейс

Все действия с почтой — только через `mailctl` (симлинк `/usr/local/bin/mailctl` или
`./mailctl` из корня workspace). Не подключайся к IMAP сам, не читай `accounts.yaml`
ради паролей и не трогай файлы KeePass.

```bash
mailctl mailbox show <slug>          # состояние профиля
mailctl check --mailbox <slug>       # что нового с прошлой проверки
mailctl list --mailbox <slug> --limit 20
mailctl read --mailbox <slug> <uid>
mailctl search --mailbox <slug> "запрос" --since 30d
mailctl attachments --mailbox <slug> <uid> --dir out
mailctl mark --mailbox <slug> <uid> --seen
mailctl move --mailbox <slug> <uid> --to Archive
mailctl process --mailbox <slug>     # правила, dry-run
```

Полный справочник — `mailctl --help` и `README.md`.

## Порядок работы чата-ящика

1. `mailctl mailbox show <slug>` — убедись, что профиль и аккаунт совпадают.
2. `mailctl check --mailbox <slug>` — новые письма с прошлой проверки.
3. Покажи владельцу короткую сводку: сколько новых, от кого, что требует решения.
   Не пересказывай всю переписку и не вываливай тела писем без просьбы.
4. Дальше — только по запросу: `read`, `attachments`, `search`, `thread`.
5. Вложения складывай в `out/` своего профиля.

## Запреты и осторожность

- **Не удалять** письма и не очищать корзину без прямого указания владельца.
- **Не отправлять** письма и ответы без прямого указания. `send` по умолчанию dry-run;
  `--yes` — только после подтверждения текста и адресатов.
- **Не менять** папки/флаги массово без явной команды. Одиночные `mark`/`move` — можно,
  если это часть согласованной обработки.
- **Не пересылать** содержимое одного ящика в другой без указания.
- **Не публиковать** письма, адреса, вложения и пароли в git, runbook, логи и внешние сервисы.
- **Не обходить** отсутствие пароля приложения: если `accounts test` вернул
  `Application-specific password required`, скажи об этом управляющему чату/владельцу,
  не пытайся подбирать пароль.

## Секреты

- Пароли приложений — только в KeePass, запись `IMAP — <email>`.
- В `accounts.yaml` — только `secret.entry`. Пароль не печатается ни одной командой.
- Новый пароль: `mailctl accounts set-secret <slug> --stdin` (ввод через stdin, не argv).

## Ссылки из переписок

Ссылки на скачивание (`disk.yandex.ru`, `disk.360.yandex.ru`, Sarex, Dropbox и аналоги)
из писем изучаемого проекта — полноправные исходные материалы. Если задача требует
изучения проекта, собери такие ссылки в границах темы и периода, отработай каждую
(скачать, изучить, зафиксировать дату/версию) и сохрани след в `out/`. Битые и
недоступные ссылки фиксируй явно, не пропускай молча.

## Состояние и диагностика

- `state/mailctl.sqlite3` — локальный индекс и чекпойнты. Не редактировать вручную.
- `mailctl doctor` — окружение, KeePass, база, профили.
- `mailctl accounts test --all` — живая проверка всех включённых ящиков.
- `mailctl store stats` — что уже в индексе.

## Добавление нового ящика (только управляющий чат)

```bash
mailctl accounts add --email you@example.com --provider yandex
mailctl accounts set-secret you-example-com --stdin
mailctl accounts test you-example-com
mailctl folders --account you-example-com --counts --save-map
mailctl mailbox init you-example-com --account you-example-com \
  --title "you@example.com" --purpose "…" --folders INBOX
mailctl mailbox prompt you-example-com
```

После создания профиля новый чат открывается в `mailboxes/<slug>/` и получает
`PROMPT.md`. Управляющий чат отвечает за то, чтобы пароль был в KeePass, а профиль —
в списке `mailctl mailbox list`.
