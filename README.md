**← [Все проекты · All projects](https://github.com/rukazax?tab=repositories)**

# DeepSeek Harness · Plugins

<p align="center">
  <img src="assets/banner.svg" alt="DeepSeek Harness plugins" width="100%">
</p>

<p align="center">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-blue.svg">
  <img alt="node" src="https://img.shields.io/badge/node-%E2%89%A522.19-339933.svg">
  <img alt="python" src="https://img.shields.io/badge/python-3.12-3776AB.svg">
  <img alt="dsh" src="https://img.shields.io/badge/DeepSeek%20Harness-0.2.2--rc.3-4B6BFB.svg">
  <img alt="languages" src="https://img.shields.io/badge/docs-RU%20%7C%20EN-8A2BE2.svg">
</p>

**RU** · [English](#english)

---

## О проекте

Репозиторий плагинов и MCP-серверов для **DeepSeek Harness (DSH)**. Каждый пакет оформлен по правилам DSH:
`package.json` с секцией `dsh.bundle`, `cordis.patch.yml`, документация, тестовый стенд, лицензия.

Комплект решает прикладную задачу: подключить к DSH внешние системы (GitHub и другие) через
MCP-протокол и дать агентам единый, предсказуемый доступ к ним — без ручных скриптов на каждый случай.

## Состав

| Пакет | Назначение | Стек |
|---|---|---|
| [`dsh-mcp-client`](packages/dsh-mcp-client) | MCP-клиент для DSH: запускает MCP-серверы и регистрирует их инструменты как родные инструменты DSH | Node.js (ESM) |
| [`mcp-github-universal`](packages/mcp-github-universal) | Универсальный доступ к GitHub по MCP: официальный удалённый сервер GitHub (репозитории, issues, PR, Actions, code security) + локальный Git-сервер | Удалённый MCP + Python 3.12 (venv) |
| [`dsh-memory-hub`](packages/dsh-memory-hub) | Общая память всех чатов и workspace: векторный recall, кэш задач, авто-рутины, Obsidian, профиль стиля, недельный анализ | Node.js 22 (`node:sqlite`) |
| [`mcp-cua`](packages/mcp-cua) | Computer use для Windows: окна, UIA-дерево, скриншоты, клики и ввод через Cua Driver 0.28.0 | Node.js (ESM) |
| [`dsh-sync`](packages/dsh-sync) | Двусторонняя синхронизация истории сессий DSH между Windows-установкой и Linux-инстансом: sha256, конвертация `cwd` в заголовке, push/pull, бэкапы конфликтов. Утилита, а не плагин: `cordis.patch.yml` не требуется | PowerShell 5.1 + Node.js 22 |
| [`dsh-profile-doctor`](packages/dsh-profile-doctor) | Профиль DSH отдельно от ядра: находит копии официальных пакетов, устаревшие исключения совместимости и несовместимые плагины, чинит их — обновление ядра больше не ломает старт. Инструмент, а не плагин | Node.js 22 (ESM) |
| [`dsh-llm-failover`](packages/dsh-llm-failover) | Автопереключение модели при 429/квоте провайдера: перехват неудачного запроса, повтор на следующей разрешённой модели, сообщение в сессию | Node.js (ESM) |
| [`dsh-autorouter`](packages/dsh-autorouter) | Экономичный AutoRouter `autorouter/auto` (1.0.0): выбирает самый дешёвый совместимый по качеству маршрут (DeepSeek Flash @ Polza `relace/prime` для коротких/uncached, official Flash для длинных cache-heavy, V4 Pro для hard, official Flash для image), sticky-кэш, failover; ручной выбор провайдеров сохранён. Модель по умолчанию web-профиля (22.12.2026) | Node.js (ESM) |
| [`dsh-autorouter-polza`](packages/dsh-autorouter-polza) | Провайдер `autorouter-polza/auto`: самая бюджетная подходящая модель Polza.ai у самого бюджетного официального провайдера, sticky-кэш, fallback и cooldown; бейдж «AutoRouter-Polz» с именем и иконкой модели в композере | Node.js (ESM) |
| [`dsh-autoharness`](packages/dsh-autoharness) | Самообучение агента: из сессии вытаскиваются повторяемые приёмы и складываются в собственные скиллы `ah-*` через промоутер | Node.js (ESM) |
| [`dsh-session-link`](packages/dsh-session-link) | Связь сессий: модель и подагенты для конкретной сессии, ссылки на связанные чаты, передача задач между ними | Node.js (ESM) |
| [`dsh-zvno-subagent-policy`](packages/dsh-zvno-subagent-policy) | Политика моделей подагентов: дописывает разрешённый список в сессии, созданные до включения allowlist | Node.js (ESM) |
| [`dsh-command-agent-skills`](packages/dsh-command-agent-skills) | Слэш-команды по каталогу скиллов: список и вызов скилла прямо из композера | Node.js (ESM) |
| [`dsh-local-settings`](packages/dsh-local-settings) | Локальные настройки хоста поверх профиля — правки, которые не должны попадать в общий конфиг | Node.js (ESM) |
| [`dsh-scroll-to-answer`](packages/dsh-scroll-to-answer) | Прокрутка к началу ответа после регенерации вместо прыжка в конец длинной реплики | Node.js (ESM), клиент |
| [`dsh-skill-replica`](packages/dsh-skill-replica) | Пакет скиллов `replica`: чистое пересоздание приложения/сайта — реконструкция, дизайн-система, оценка совпадения | Markdown-скиллы |

## Архитектура

<p align="center">
  <img src="assets/architecture-ru.png" alt="Архитектура" width="92%">
</p>

```mermaid
flowchart LR
    U[Пользователь] --> DSH[DeepSeek Harness]
    DSH --> P[dsh-mcp-client]
    P -->|streamable-http + PAT| S3[mcp-github-universal]
    S3 --> GH[GitHub API: repos · issues · PR · Actions]
    S3 --> LG[Локальный git: commit · diff · ветки]
    DSH --> MEM[dsh-memory-hub]
    MEM --> RU2[node:sqlite · вектор+BM25]
    MEM --> OBS[Obsidian vault · Факты и рутины]
```

## Быстрый старт

### 1. Плагин MCP-клиента

```bash
# 1) скопировать пакет в профиль DSH
cp -r packages/dsh-mcp-client ~/.dsh/profiles/desktop/node_modules/@local/dsh-mcp-client

# 2) добавить в профиль: package.json → dsh.profile.bundles, затем перезапустить DSH
```

В DSH появятся инструменты с префиксами `github__*` и `git__*`.

### 2. MCP-серверы (отдельно от DSH)

```bash
```

Подключение в MCP-клиентах — см. [README пакета](packages/dsh-mcp-client/README.md).

## Схемы и документация

- [Архитектура и схемы](docs/ru/architecture.md) · [Architecture (EN)](docs/en/architecture.md)
- [Правила разработки и публикации](CONTRIBUTING.md) — двуязычные
- [Глобальное правило публикации](docs/ru/global-rule.md) · [Global rule (EN)](docs/en/global-rule.md)
- [mcp-github-universal: GitHub по MCP](docs/ru/mcp-github-universal.md) · [mcp-github-universal (EN)](docs/en/mcp-github-universal.md)
- [dsh-memory-hub: общий контекст памяти](docs/ru/dsh-memory-hub.md) · [dsh-memory-hub (EN)](docs/en/dsh-memory-hub.md)
- [dsh-sync: синхронизация истории сессий](docs/ru/dsh-sync.md) · [dsh-sync (EN)](docs/en/dsh-sync.md)
- [mcp-cua: управление рабочим столом](docs/ru/mcp-cua.md)
- [Linux (Ubuntu): установка комплекта](docs/ru/linux-install.md)
- [Безопасность и секреты](docs/ru/security.md) · [Security (EN)](docs/en/security.md)

## Правила

1. Плагины разрабатываются по контракту DSH: `package.json` → `dsh.bundle.patch`, `cordis.patch.yml`, README.
2. Каждый пакет автономен: не тянет зависимости хоста без необходимости, не хранит секреты в коде.
3. Все новые плагины, настройки и правила публикуются в этот репозиторий **автоматически** — вместе
   с ранее созданными, которые дополняются и поддерживаются — без отдельного запроса и подтверждения.
4. Документация — двуязычная (RU/EN), в стиле GitHub: заголовки, таблицы, схемы, примеры команд;
   текст — человеческим языком, эмодзи — умеренно.
5. Секреты — только в защищённом хранилище (`_secrets`), не в репозитории.

## Безопасность

- Учётные данные читаются из локального защищённого файла, который **не коммитится**.
- Записывающие операции MCP-инструментов требуют явного `confirm=true`.

## Лицензия

[MIT](LICENSE) © 2026 rukazax

---

## English

Repository of **DeepSeek Harness (DSH)** plugins and MCP servers. Every package follows DSH conventions:
`package.json` with `dsh.bundle`, `cordis.patch.yml`, documentation, test harness, license.

The kit connects DSH to external systems (GitHub and others) through MCP and gives agents a single,
predictable access path — no ad-hoc scripts per task.

| Package | Purpose | Stack |
|---|---|---|
| [`dsh-mcp-client`](packages/dsh-mcp-client) | MCP client for DSH: spawns MCP servers and registers their tools as native DSH tools | Node.js (ESM) |
| [`mcp-github-universal`](packages/mcp-github-universal) | Universal GitHub access over MCP: the official remote GitHub server (repositories, issues, PRs, Actions, code security) + a local Git server | Remote MCP + Python 3.12 (venv) |
| [`dsh-memory-hub`](packages/dsh-memory-hub) | Shared memory of all chats and workspaces: vector recall, task cache, auto-routines, Obsidian, style profile, weekly analysis | Node.js 22 (`node:sqlite`) |
| [`mcp-cua`](packages/mcp-cua) | Computer use for Windows: windows, UIA tree, screenshots, clicks and typing through Cua Driver 0.28.0 | Node.js (ESM) |
| [`dsh-sync`](packages/dsh-sync) | Two-way sync of DSH session history between a Windows install and a Linux instance: sha256, header `cwd` conversion, push/pull, conflict backups. A utility, not a plugin: no `cordis.patch.yml` needed | PowerShell 5.1 + Node.js 22 |
| [`dsh-profile-doctor`](packages/dsh-profile-doctor) | Keeps a DSH profile isolated from the core: finds copies of official packages, stale compatibility exemptions and incompatible plugins, repairs them — a core update no longer breaks startup. A tool, not a plugin | Node.js 22 (ESM) |
| [`dsh-llm-failover`](packages/dsh-llm-failover) | Automatic model failover on provider 429/quota: intercepts the failed request, retries on the next allowed model, reports into the session | Node.js (ESM) |
| [`dsh-autorouter`](packages/dsh-autorouter) | Cost-aware `autorouter/auto` AutoRouter (1.0.0): picks the cheapest quality-compatible route (DeepSeek Flash @ Polza `relace/prime` for short/uncached work, official Flash for long cache-heavy sessions, V4 Pro for hard tasks, official Flash for images), sticky prompt cache, failover; manual provider selection preserved. Default model of the web profile (22.12.2026) | Node.js (ESM) |
| [`dsh-autorouter-polza`](packages/dsh-autorouter-polza) | `autorouter-polza/auto` provider: picks the cheapest suitable Polza.ai model and cheapest official provider, sticky prompt cache, fallback/cooldown; shows the `AutoRouter-Polz` badge with current model name and icon in the composer | Node.js (ESM) |
| [`dsh-autoharness`](packages/dsh-autoharness) | Agent self-learning: repeated techniques are mined from a session and distilled into its own `ah-*` skills through a promoter | Node.js (ESM) |
| [`dsh-session-link`](packages/dsh-session-link) | Session linking: model and subagents for one session, links to related chats, task hand-off between them | Node.js (ESM) |
| [`dsh-zvno-subagent-policy`](packages/dsh-zvno-subagent-policy) | Subagent model policy: appends the allowed list to sessions created before the allowlist existed | Node.js (ESM) |
| [`dsh-command-agent-skills`](packages/dsh-command-agent-skills) | Slash commands over the skill catalog: list and invoke a skill right from the composer | Node.js (ESM) |
| [`dsh-local-settings`](packages/dsh-local-settings) | Host-local settings on top of the profile — overrides that must not leak into the shared config | Node.js (ESM) |
| [`dsh-scroll-to-answer`](packages/dsh-scroll-to-answer) | Scrolls to the start of a regenerated answer instead of jumping to the end of a long reply | Node.js (ESM), client |
| [`dsh-skill-replica`](packages/dsh-skill-replica) | `replica` skill pack: clean-room rebuild of an app or site — recon, design system, parity scoring | Markdown skills |

```mermaid
flowchart LR
    U[User] --> DSH[DeepSeek Harness]
    DSH --> P[dsh-mcp-client]
    P -->|streamable-http + PAT| S3[mcp-github-universal]
    S3 --> GH[GitHub API: repos · issues · PR · Actions]
    S3 --> LG[Local git: commit · diff · branches]
    DSH --> MEM[dsh-memory-hub]
    MEM --> RU2[node:sqlite · vector+BM25]
    MEM --> OBS[Obsidian vault · facts and routines]
```

### Diagrams and documentation

- [mcp-github-universal: GitHub over MCP](docs/en/mcp-github-universal.md) · [mcp-github-universal (RU)](docs/ru/mcp-github-universal.md)
- [dsh-sync: session history sync](docs/en/dsh-sync.md) · [dsh-sync (RU)](docs/ru/dsh-sync.md)
- [mcp-apps-universal: apps MCP connector](docs/en/mcp-apps-universal.md) · [RU](docs/ru/mcp-apps-universal.md)
- [dsh-composer-alt-enter: Alt+Enter](docs/en/dsh-composer-alt-enter.md)
- [mcp-cua: desktop control](docs/en/mcp-cua.md)
- [Linux (Ubuntu): installing the kit](docs/en/linux-install.md)

### Quick start

```bash
cp -r packages/dsh-mcp-client ~/.dsh/profiles/desktop/node_modules/@local/dsh-mcp-client
# add "@local/dsh-mcp-client" to dsh.profile.bundles in package.json, restart DSH
```

### Rules

1. Plugins follow the DSH contract (`dsh.bundle.patch`, `cordis.patch.yml`, README).
2. Every package is self-contained and keeps secrets out of code.
3. New plugins, settings and rules are published to this repository **automatically** — together
   with previously created ones, which are backfilled and maintained — without a separate request or confirmation.
4. Documentation is bilingual (RU/EN) in GitHub style: headings, tables, diagrams, command examples;
   the text is human-readable, emojis are used sparingly.
5. Secrets live only in the local protected store (`_secrets`), never in the repository.

### Security

- Credentials are read from a local protected file that is **never committed**.
- MCP write operations require explicit `confirm=true`.

### License

[MIT](LICENSE) © 2026 rukazax

---

#deepseek-harness #dsh-plugin #mcp #model-context-protocol #nodejs #python #ru-en
