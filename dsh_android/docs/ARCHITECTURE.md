# Архитектура: приложение DSH для Android и общая память DSH на VPS

Две блок-схемы: как устроено Android-приложение и как DSH пишет и читает общую память на сервере.
Источники схем — `docs/diagram-app.dot` и `docs/diagram-memory.dot` (Graphviz), рядом отрендеренные PNG:

```bash
dot -Tpng -Gdpi=130 docs/diagram-app.dot    -o docs/diagram-app.png
dot -Tpng -Gdpi=130 docs/diagram-memory.dot -o docs/diagram-memory.png
```

---

## Схема 1. Приложение `ru.x1o.dsh` и его связи с VPS

![Схема 1 — приложение и VPS](diagram-app.png)

```mermaid
flowchart LR
  subgraph PHONE["Телефон HONOR FCP-N49 · APK 1.9.27"]
    MA["MainActivity · WebView<br/>https://x1o.ru/dsh"]
    ADAPT["android-adapt.js 1.3<br/>viewport · зоны нажатия · тема · desk-full"]
    LINK["LinkActivity<br/>внешние ссылки · /browser/"]
    UP["Updater<br/>version.json → APK"]
    AUX["AccessibilityAgent · NotificationAgent<br/>ScreenCapture · AppLog · Metrics · Boot"]
    CS["ControlService (FGS)<br/>long-poll /phone/"]
    STEP["StepService (FGS)<br/>TYPE_STEP_COUNTER"]
    HS["HealthSync / StepCounter<br/>health-YYYY-MM-DD.json"]
    HC["HealthAgent<br/>Health Connect (выкл. на Honor)"]
  end
  subgraph VPS["VPS x1o.ru"]
    NGX["nginx :443"]
    BR["мост x1o-phone :9097 /phone/"]
    SHARE["папка обмена<br/>/ai/api/share/upload"]
    STAT["статика /android/"]
    DSH["DSH web · dsh.service :3080"]
    ING["x1o-health-ingest.timer"]
    ZD["дневник «Здоровье»"]
    MEM["общая память DSH<br/>см. схему 2"]
  end
  MA --> NGX
  ADAPT -.-> MA
  LINK --> NGX
  UP <--> STAT
  CS <--> BR
  AUX -.-> CS
  STEP --> HS
  HC -.-> HS
  HS --> SHARE --> ING --> ZD
  NGX --> BR
  NGX --> SHARE
  NGX --> STAT
  NGX --> DSH
  DSH --> MEM
```

| Что | Где | Зачем |
|---|---|---|
| `MainActivity` + `android-adapt.js` | WebView `https://x1o.ru/dsh` | интерфейс DSH, адаптация под телефон: viewport, зоны нажатия, тема, разворот панели «Рабочий стол» |
| `LinkActivity` | отдельное окно | внешние ссылки и `/browser/` (Chrome на Xvfb `:98`, noVNC 6081) |
| `ControlService` (FGS) | long-poll `https://x1o.ru/phone/` | канал «сервер → телефон»: `shot · tap · swipe · text · key · ui · notif · clip · filehash · pull · push · install · logs · diag · js · health` |
| `AccessibilityAgent` | служба доступности | жесты, UI-дерево (включая системные диалоги), скриншоты через `canTakeScreenshot` |
| `NotificationAgent` | listener | чтение и сброс уведомлений |
| `ScreenCapture` | MediaProjection | запасной путь скриншотов (на Android 14+ не объявляем FGS тип `mediaProjection`) |
| `StepService` + `HealthSync` | сенсор `TYPE_STEP_COUNTER` | шаги по суткам, файл `health-*.json` раз в час → папка обмена |
| `HealthAgent` | `android.health.connect` (API 34+) | сон, пульс, SpO2, калории — только если Health Connect разрешён (на Honor выключен системой) |
| `Updater` | `/android/version.json` | проверка и установка обновлений APK |

---

## Схема 2. DSH и общая память на VPS

![Схема 2 — память: запись → хранение → возврат](diagram-memory.png)

```mermaid
flowchart LR
  subgraph SRC["1. Источники"]
    SESS["Сессии DSH<br/>web · Android · Telegram-топики"]
    BOARD["board · decide · artefact"]
    KB["kb add / supersede · books add"]
    DOCS["документы, сканы, OCR"]
    STYLE["стиль автора (memory_style)"]
  end
  subgraph CAP["2. Захват и индексация"]
    HUB["memory-hub capture<br/>chat_user · chat_assistant · task · doc"]
    LRF["lightrag-ingest-files.timer"]
    LRD["lightrag-ingest-dsh<br/>(падает — см. журнал)"]
    KBM["kb-maintain.timer · x1o-kb-verify.timer"]
  end
  subgraph STORE["3. Хранилища"]
    CTX["ctxdb.sqlite<br/>mh_sessions · mh_goals · mh_skills<br/>FTS5 + TF-IDF 4096"]
    LRG["LightRAG :9621<br/>/var/lib/lightrag · граф ~20 тыс. узлов"]
    KND["/var/lib/dsh-knowledge<br/>claims · hits · encyclopedia · library"]
    VLT["Obsidian vault<br/>Facts / Tasks / Routines"]
  end
  subgraph REC["4. Возврат в контекст"]
    INJ["инъекция в systemPrompt<br/>recall ≥ 0.38 · 4 фрагмента · ≤1200 симв.<br/>LightRAG mix · topK 30 · ≤800"]
    TOOLS["memory_search · graph · source<br/>analyze · routines · saved · goal · style"]
    CLI["kb find · encyclopedia show · books find"]
  end
  AGENT["АГЕНТ DSH"]
  VIEW["/ai/memory · /ai/stats"]
  MAINT["обслуживание: purge-failed · prune-isolated<br/>memory-maintenance · OOM-guard"]

  SESS --> HUB --> CTX
  BOARD --> HUB
  BOARD -.-> LRD
  DOCS --> LRF --> LRG
  KB --> KBM --> KND
  HUB -.-> VLT
  CTX --> INJ
  LRG --> INJ
  KND --> CLI
  INJ --> AGENT
  TOOLS --> AGENT
  CLI --> AGENT
  AGENT --> SESS
  CTX -.-> VIEW
  LRG -.-> VIEW
  KND -.-> VIEW
  MAINT -.-> CTX
  MAINT -.-> LRG
```

| Слой | Что | Файлы и параметры |
|---|---|---|
| 1. Источники | каждая реплика любой сессии (веб, приложение, Telegram-топики), задачи `board`, решения `decide`, знания `kb`, документы, профиль стиля | `/var/lib/dsh-system/*.jsonl`, `/var/lib/dsh-knowledge/claims.jsonl` |
| 2. Захват | `memory-hub` пишет пары «вопрос/ответ», задачи и документы; файлы индексируются таймером; знания проверяются `kb-maintain` | плагин `@local/dsh-memory-hub` в профиле `/root/.dsh/profiles/web` |
| 3. Хранение | `ctxdb.sqlite` (51 МБ, FTS5 + TF-IDF 4096), LightRAG (граф ~19 984 узла, 28 файлов, 781 МБ), `dsh-knowledge`, Obsidian vault | `/root/.dsh/memory/ctxdb.sqlite`, `/var/lib/lightrag`, `/var/lib/dsh-knowledge`, `/root/.obsidian/vault` |
| 4. Возврат | инъекция в `systemPrompt` перед ходом агента + инструменты памяти + CLI знаний | `recallLimit 4`, `minRecallScore 0.38`, `recallChars 1200`, `lightragMode mix`, `lightragTopK 30`, `lightragChars 800` |
| Витрины | состояние памяти и статистика | страницы `/ai/memory`, `/ai/stats` (сервис `dsh-dashboard`) |
| Обслуживание | чистка «висячих» узлов и неудачных документов, лимиты памяти | `lightrag` maintenance, `x1o-memory-maintenance.timer`, `x1o-platform-memory.timer`, `MemoryHigh/Max` |

**Петля обучения.** Ответ агента становится новой репликой → `memory-hub` её захватывает → следующая
сессия получает её в recall. Поэтому одна и та же работа не делается дважды: сначала `memory_search`,
потом действие.

---

## Известные особенности (проверено 13.12.2026)

| Что | Состояние | Где смотреть |
|---|---|---|
| `lightrag-ingest-dsh.service` | **failed** (последняя попытка 10.12 16:01) — решения/задачи не попадают в LightRAG; в `ctxdb` попадают штатно | `journalctl -u lightrag-ingest-dsh` |
| Health Connect на Honor | выключен системой, разрешения не выдаются | `phone health status` → `intents` пустые |
| Скриншоты | служба доступности (`canTakeScreenshot`), MediaProjection — запасной путь | журнал приложения, тег `shot` |
| Шаги | аппаратный счётчик, отдельная метрика `steps_phone` в дневнике | `phone health steps` |
