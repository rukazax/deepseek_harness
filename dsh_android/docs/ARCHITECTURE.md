# Архитектура: приложение DSH для Android + вся организация памяти DSH на VPS

Три схемы одного контура: **объединённая** (всё вместе и все таймеры), **приложение**, **память детально**.
Источники — Graphviz (`docs/*.dot`), рядом PNG и SVG:

```bash
dot -Tpng -Gdpi=120 docs/diagram-all.dot    -o docs/diagram-all.png      # объединённая
dot -Tpng -Gdpi=130 docs/diagram-app.dot    -o docs/diagram-app.png      # приложение
dot -Tpng -Gdpi=130 docs/diagram-memory.dot -o docs/diagram-memory.png   # память
```

Проверено по системе 13.12.2026: `systemctl list-timers --all`, `ss -ltnp`, `journalctl -u lightrag-ingest-dsh`,
размеры файлов памяти. Что было исправлено в первой версии схем — в конце документа.

---

## Схема 3 (объединённая). Память DSH и подключение APK, со всеми таймерами

![Схема 3 — объединённая](diagram-all.png)

```mermaid
flowchart TB
  subgraph PHONE["Телефон · APK ru.x1o.dsh 1.9.27"]
    MA["WebView x1o.ru/dsh<br/>android-adapt.js 1.3"]
    CS["ControlService (FGS)<br/>long-poll /phone/"]
    HS["StepService → HealthSync<br/>health-YYYY-MM-DD.json"]
  end
  subgraph EDGE["VPS · вход"]
    NGX["nginx :443"]
    DSH["dsh.service :3080"]
    DASH["дашборд :9098<br/>/ai · /ai/memory"]
    BR["мост x1o-phone :9097"]
    SHARE["папка обмена"]
    ING["x1o-health-ingest (30 мин)"]
    ZD["дневник «Здоровье»"]
    HUA["x1o-huawei-pull (07:00)"]
  end
  subgraph CAP["Память · захват"]
    HUB["memory-hub"]
    MEET["x1o-meeting-ingest (15 мин)"]
    LRF["lightrag-ingest-files (04:20)"]
    PMEM["platform-memory-sync (1-го)"]
    KBM["kb-maintain (05:30)"]
    LRD["lightrag-ingest-dsh (FAILED)"]
  end
  subgraph STORE["Память · хранилища"]
    CTX["ctxdb.sqlite 51 МБ"]
    LRG["LightRAG :9621<br/>~19 984 узла"]
    KND["/var/lib/dsh-knowledge"]
    VLT["vault /root/.dsh/obsidian/vault"]
    GML["GraphML /root/ka_baza/memory-graph"]
  end
  subgraph REC["Память · возврат"]
    INJ["systemPrompt: recall ≥0.38, 4 фрагм., ≤1200<br/>LightRAG mix topK 30"]
    TOOLS["memory_* инструменты"]
    CLI["kb · encyclopedia · books"]
  end
  AGENT["Агент DSH"]
  MA --> NGX --> DSH
  CS <--> BR
  HS --> SHARE --> ING --> ZD
  HUA --> ZD
  NGX --> DASH
  DSH --> HUB --> CTX
  DSH -.-> LRD
  MEET -.-> HUB
  LRF --> LRG
  PMEM --> KND
  KBM --> KND
  HUB -.-> VLT --> GML
  CTX --> INJ
  LRG --> INJ
  KND --> CLI
  INJ --> AGENT
  TOOLS --> AGENT
  CLI --> AGENT
  AGENT --> DSH
```

| Слой | Что входит | Где |
|---|---|---|
| Телефон | WebView+адаптер, `ControlService`, шаги/`HealthSync`, служба доступности, `Updater` | APK 1.9.27, `https://x1o.ru/dsh` |
| Вход на VPS | nginx `:443` (auth), `dsh.service :3080`, дашборд `:9098`, мост `:9097`, папка обмена | `/opt/dsh-system/dashboard/server.py`, `/opt/x1o-phone/bridge.py` |
| Захват памяти | `memory-hub` (реплики, задачи, документы), встречи, файлы, внешние ИИ-платформы, `kb` | профиль `/root/.dsh/profiles/web` |
| Хранилища | `ctxdb.sqlite` 51 МБ, LightRAG 19 984 узла / 781 МБ, `dsh-knowledge`, Obsidian vault, GraphML | `/root/.dsh/memory/`, `/var/lib/lightrag`, `/var/lib/dsh-knowledge`, `/root/.dsh/obsidian/vault`, `/root/ka_baza/memory-graph` |
| Возврат | инъекция в `systemPrompt`, инструменты `memory_*`, CLI знаний | параметры `recallLimit 4`, `minRecallScore 0.38`, `lightragMode mix` |
| Синхронизация | GraphML и KeePass уезжают на телефон и ПК через Syncthing | `/root/ka_baza` |

---

## Часы: все таймеры контура (MSK)

| Расписание | Таймер | Что делает | Слой |
|---|---|---|---|
| каждые 5 мин | `x1o-phone-fixup` | связь с телефоном, doze-белый список, KeePassDX | APK |
| каждые 10 мин | `x1o-secrets` | `/run/x1o/secrets.env` из KeePass | вход |
| каждые 15 мин | `x1o-meeting-ingest` | локальная расшифровка встреч → задачи на доске | память |
| каждые 15 мин | `x1o-sync-conflicts` | конфликты Syncthing | синхронизация |
| каждые 30 мин | `x1o-health-ingest` | `health-*.json` → дневник «Здоровье» | APK |
| раз в час | `x1o-i18n` | переводы портала | портал |
| раз в 6 ч | `x1o-ru-routes` | маршруты РФ-канала | сеть |
| 04:20 | `lightrag-ingest-files` | файлы и документы → граф LightRAG | память |
| 04:30 1-го | `x1o-memory-maintenance` | бэкап, дедуп, чистка графа, ретенция | память |
| 04:34 | `x1o-runbook-sync` | runbook → копия и KeePass | обслуживание |
| 04:48 | `x1o-dsh-surrogates-check` | суррогаты профиля DSH | обслуживание |
| 05:30 | `dsh-graph-export` | vault Obsidian + GraphML из графа памяти | память |
| 05:30 | `kb-maintain` | `kb verify` + пересборка энциклопедии | память |
| 06:00 | `dsh-report` | агентский отчёт | обслуживание |
| 06:40 1-го | `x1o-platform-memory` | внешние ИИ-платформы → `kb` + LightRAG | память |
| 07:00 | `x1o-huawei-pull` | Huawei Health (шаги, сон) → дневник | APK |
| 07:40 Пн | `x1o-security-audit` | недельный аудит безопасности | безопасность |
| 08:10 | `x1o-security-report` | суточный отчёт в Telegram | безопасность |
| 09:20 Пн | `x1o-kb-verify` | проверка источников знаний и свежести | память |
| 04:44 раз в 3 дня | `x1o-maintenance` | обслуживание сервера | обслуживание |
| 07:23 Вс | `x1o-cleanup` | уборка снимков, `/tmp`, старых бэкапов | обслуживание |

---

## Схема 1. Приложение `ru.x1o.dsh` и его связи с VPS

![Схема 1 — приложение и VPS](diagram-app.png)

```mermaid
flowchart LR
  MA["MainActivity · WebView"] --> NGX["nginx :443"]
  ADAPT["android-adapt.js 1.3"] -.-> MA
  LINK["LinkActivity · /browser/"] --> NGX
  UP["Updater"] <--> STAT["статика /android/"]
  CS["ControlService (FGS)"] <--> BR["мост :9097"]
  AUX["a11y · уведомления · скриншоты<br/>AppLog · Metrics · Boot"] -.-> CS
  STEP["StepService · TYPE_STEP_COUNTER"] --> HS["HealthSync"]
  HC["HealthAgent · Health Connect (выкл.)"] -.-> HS
  HS --> SHARE["папка обмена"] --> ING["x1o-health-ingest"] --> ZD["дневник"]
  NGX --> DSH["dsh.service :3080"]
  NGX --> BR
  NGX --> SHARE
  NGX --> STAT
  DSH --> MEM["память (схема 2-3)"]
```

| Компонент | Канал | Зачем |
|---|---|---|
| `MainActivity` + `android-adapt.js` | WebView `https://x1o.ru/dsh` | интерфейс, адаптация: viewport, зоны нажатия, тема, разворот панели «Рабочий стол» |
| `ControlService` (FGS) | long-poll `/phone/` ↔ мост `:9097` | команды сервера: `shot · tap · text · key · ui · notif · js · install · logs · health` |
| `AccessibilityAgent` | служба доступности | жесты, UI-дерево (включая системные диалоги), скриншоты `canTakeScreenshot` |
| `StepService` + `HealthSync` | сенсор `TYPE_STEP_COUNTER` | шаги по суткам → `health-*.json` раз в час |
| `HealthAgent` | `android.health.connect` API 34+ | сон, пульс, SpO2, калории (на Honor недоступно) |
| `LinkActivity` | `/browser/` (Xvfb `:98`, noVNC 6081) | внешние ссылки и браузер на сервере |
| `Updater` | `/android/version.json` | проверка и установка обновлений |

---

## Схема 2. Память детально: запись → хранение → возврат

![Схема 2 — память](diagram-memory.png)

```mermaid
flowchart LR
  SESS["Сессии DSH"] --> HUB["memory-hub"]
  BOARD["board · decide · artefact"] --> HUB
  MEET["встречи (расшифровка)"] -.-> HUB
  DOCS["документы, OCR"] --> LRF["lightrag-ingest-files"]
  KB["kb add · books add"] --> KBM["kb-maintain · kb-verify"]
  PMEM["platform-memory-sync"] --> KND["dsh-knowledge"] & LRG["LightRAG :9621"]
  HUB --> CTX["ctxdb.sqlite"]
  HUB -.-> VLT["Obsidian vault"]
  VLT --> GML["GraphML → Syncthing"]
  LRF --> LRG
  LRD["lightrag-ingest-dsh (FAILED)"] -.-> LRG
  CTX --> INJ["systemPrompt"]
  LRG --> INJ
  KND --> CLI["kb · encyclopedia · books"]
  INJ --> AGENT["Агент DSH"]
  CLI --> AGENT
  AGENT --> SESS
```

| Слой | Что | Файлы и параметры |
|---|---|---|
| 1. Источники | реплики всех сессий (веб, приложение, Telegram-топики), задачи `board`, решения `decide`, `kb`/`books`, документы, встречи, профиль стиля | `/var/lib/dsh-system/*.jsonl`, `/var/lib/dsh-knowledge/claims.jsonl` |
| 2. Захват | `memory-hub` (пары вопрос/ответ, задачи, документы), `lightrag-ingest-files`, `x1o-meeting-ingest`, `platform-memory-sync`, `kb-maintain` | плагин `@local/dsh-memory-hub` в профиле `/root/.dsh/profiles/web` |
| 3. Хранение | `ctxdb.sqlite` (51 МБ, FTS5 + TF-IDF 4096), LightRAG (19 984 узла, 28 файлов, 781 МБ), `dsh-knowledge`, Obsidian vault, GraphML | `/root/.dsh/memory/ctxdb.sqlite`, `/var/lib/lightrag`, `/var/lib/dsh-knowledge`, `/root/.dsh/obsidian/vault`, `/root/ka_baza/memory-graph/memory-graph.graphml` |
| 4. Возврат | инъекция в `systemPrompt` + инструменты + CLI | `recallLimit 4`, `minRecallScore 0.38`, `recallChars 1200`, `lightragMode mix`, `lightragTopK 30`, `lightragChars 800` |
| Витрины | `/ai/memory`, `/ai/stats` (дашборд `:9098`) | `dsh-dashboard.service` |
| Обслуживание | чистка графа, дедуп, бэкап, лимиты памяти | `x1o-memory-maintenance` (1-го 04:30 UTC), `MemoryHigh/Max` |

**Петля памяти.** Ответ агента → новая реплика → `memory-hub` → `ctxdb` + vault → следующая сессия
получает это в recall. Отсюда правило: сначала `memory_search`, потом действие.

---

## Что проверено и что исправлено в первой версии схем

| Утверждение | Проверка | Итог |
|---|---|---|
| Obsidian vault `/root/.obsidian/vault` | `ls /root/.dsh/obsidian/vault` — 7 записей | **исправлено**: `/root/.dsh/obsidian/vault` |
| GraphML-экспорт памяти | `dsh-graph-export` → `POST :9098/api/graph-export`, файл `/root/ka_baza/memory-graph/memory-graph.graphml` | **добавлено**: слой экспорта и Syncthing |
| Дашборд на `:3080` | `ss -ltnp`: `:3080` — dsh, `:9098` — `/opt/dsh-system/dashboard/server.py` | **уточнено**: дашборд `:9098` |
| Встречи и внешние ИИ-платформы не были показаны | `x1o-meeting-ingest` (15 мин), `x1o-platform-memory` (1-го) | **добавлено** в схемы и таблицу часов |
| `lightrag-ingest-dsh` | `systemctl is-failed` → failed, последняя попытка 10.12 16:01 | зафиксировано как разрыв (красный узел) |
| `kb-verify` расписание | `OnCalendar=Mon *-*-* 06:20:00 UTC` = Пн 09:20 MSK | уточнено: еженедельно, Пн |
| Размеры хранилищ | `ctxdb.sqlite` 51 МБ, LightRAG 19 984 узла / 781 МБ / 28 файлов | подтверждено |

## Известные особенности

| Что | Состояние |
|---|---|
| `lightrag-ingest-dsh.service` | **failed** — решения и задачи доски не попадают в граф LightRAG (в `ctxdb` пишутся штатно) |
| Health Connect на Honor | выключен системой: разрешения не выдаются, сон/пульс/SpO2 недоступны |
| Шаги | аппаратный счётчик, отдельная метрика `steps_phone` в дневнике |
| Скриншоты | служба доступности (`canTakeScreenshot`), MediaProjection — запасной путь |
