# dsh-tool-sanitize

Плагин DSH: вырезает NUL-байты (`\u0000`) из результатов инструментов до записи
`tool/result` в журнал сессии.

## Зачем

Polza (OpenAI-совместимый шлюз) отвечает `HTTP 400 INVALID_REQUEST` на
tool-сообщение, содержащее NUL, даже один. NUL приходит из вывода бинарных и
лог-файлов (`tail` лога с NUL-паддингом, дампы) и остаётся в истории сессии —
после этого каждый запрос падает, пока сессию не починят вручную
(`/root/x1o/scripts/dsh-session-fixer.py`). Проверено 01.01.2027: tool-сообщение
с 2 NUL → 400, без NUL → 200; прочие управляющие символы (ANSI, `\t`, `\n`, `\r`,
`\x01`, `\x0b`, `\x1f`, `\x7f`) провайдер принимает.

## Как работает

Waterfall `tools/post-execute` с `prepend: true`: даёт отработать остальным
политикам (spill и т.п.), затем чистит финальный `content` (text-блоки) и
`additionalContexts`.

## Конфиг

```yaml
- id: tool-sanitize
  name: dsh-tool-sanitize
  config:
    strip: nul        # nul (по умолчанию) | control (все C0, кроме \t \n \r)
```

## Установка

Пакет лежит в `packages/dsh-tool-sanitize` репозитория `rukazax/deepseek_harhaness`,
в профиле — symlink в `node_modules` и запись в `cordis.patch.yml`.

## English

`dsh-tool-sanitize` strips NUL bytes (`\u0000`) from tool results before the `tool/result`
event is written to the session journal. Polza (OpenAI-compatible gateway) answers HTTP 400
`INVALID_REQUEST` to a tool message containing even a single NUL (tested 01.01.2027: 2, 14,
44, 500 NULs → 400; no NUL → 200; other control characters such as ANSI, `\t`, `\n`, `\r`,
`\x01`, `\x0b`, `\x1f`, `\x7f` are accepted). A NUL from binary/log output therefore poisons
the session permanently until it is repaired manually with
`/root/x1o/scripts/dsh-session-fixer.py`.

It hooks the `tools/post-execute` waterfall with `prepend: true`, lets other policies (spill
etc.) run first, then cleans the final `content` (text blocks) and `additionalContexts`.

Config: `strip: nul` (default) or `strip: control` (all C0 except `\t \n \r`).

Install: package in `packages/dsh-tool-sanitize` of `rukazax/deepseek_harness`; symlink into
the profile `node_modules` and an `- insert:` entry in `cordis.patch.yml`.
