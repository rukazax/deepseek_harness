# Changelog — dsh-tool-sanitize

## 0.1.0 — 2027-01-01

### Added / Добавлено

- **RU:** плагин `tools/post-execute` (prepend): вырезает NUL (`\u0000`) из text-блоков
  результатов инструментов и `additionalContexts` до записи `tool/result` в журнал сессии.
  Причина: Polza отвечает HTTP 400 `INVALID_REQUEST` на tool-сообщение с NUL, даже одним
  (проверено 01.01.2027: 2/14/44/500 NUL → 400; без NUL → 200; прочие C0/ANSI принимаются).
  Режимы `strip: nul` (по умолчанию) и `strip: control`. Тест: `test-sanitize.mjs` (5/5).
- **EN:** `tools/post-execute` (prepend) plugin stripping NUL (`\u0000`) from tool-result
  text blocks and `additionalContexts` before the `tool/result` is written to the session
  journal. Polza returns HTTP 400 `INVALID_REQUEST` for a tool message containing even one
  NUL; other control characters are accepted. `strip: nul` (default) or `strip: control`.
