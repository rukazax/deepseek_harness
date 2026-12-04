# Безопасность · Security

**RU** · [English](#english)

## RU

### 1. Секреты

- Учётные данные хранятся в `_secrets/credentials.json` (вне репозитория), доступ: владелец + SYSTEM + Администраторы.
- В репозиторий не попадают: токены, пароли, cookie, сессионные файлы, персональные данные.
- Плагины читают секреты по пути из конфигурации; значение в коде отсутствует.

### 2. Права на операции

| Инструмент | Доступ |
|---|---|
| MCP-инструменты чтения | чтение |
| MCP-инструменты записи (POST/PUT/PATCH/DELETE, отправка) | только с `confirm=true` |

### 3. Рекомендации

1. Не синхронизировать `_secrets` в облака и не передавать в мессенджерах.
2. При компрометации — отозвать пароли приложений и API-ключи.
3. Проверять `MANIFEST.sha256` для контроля целостности секретов.
4. При публикации пакета — проверять отсутствие секретов в diff.

---

## English

### 1. Secrets

- Credentials live in `_secrets/credentials.json` (outside the repository); access: owner + SYSTEM + Administrators.
- Never committed: tokens, passwords, cookies, session files, personal data.
- Plugins read secrets from a configured path; no values in code.

### 2. Operation permissions

| Tool | Access |
|---|---|
| MCP read tools | read |
| MCP write tools (POST/PUT/PATCH/DELETE, send) | only with `confirm=true` |

### 3. Recommendations

1. Do not sync `_secrets` to clouds or send it through messengers.
2. On compromise, revoke app passwords and API keys.
3. Verify `MANIFEST.sha256` for secret integrity.
4. Check the diff for secrets before publishing.
