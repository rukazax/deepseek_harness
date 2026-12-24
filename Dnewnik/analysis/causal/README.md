# Причинная тетрадь «Дневника» (Causal Ledger v1)

Создано 24.12.2026 по итогам исследования ACH/«улитки» (Дорофеев, Хойер) и
утверждённому микроплану. Это слой над существующими записями и разборами: он не
переписывает старые `hypotheses.md`/`recommendations.md`, а даёт им проверяемую
машинную основу.

## Файлы

| Файл | Что хранит | Режим |
|---|---|---|
| `entities.json` | узлы графа (домены, проекты, факторы, исходы) | справочник |
| `events.jsonl` | события-факты: дата, тип, суть, источник, сущности | append-only |
| `evidence.jsonl` | улики: ссылка, утверждение, надёжность 0–1, прямая/косвенная, независимость, диагностичность | append-only |
| `hypotheses.json` | гипотезы: вопрос, статус, вероятность, альтернативы, улики, фальсификатор, тест, дата пересмотра | с историей |
| `edges.jsonl` | причинные рёбра «улитка»: причина → следствие, механизм, лаг, улики/контр-улики, альтернативы, конфаундеры, фальсификатор, статус, уверенность | новые — append-only; статус/уверенность — `update-edge` с историей |
| `recommendations.jsonl` | ledger рекомендаций: действие, метрика, база, цель, вероятность, срок, статус, исход | с историей |
| `forecasts.jsonl` | прогнозы: вопрос, вероятность, срок разрешения, исход, Brier | с историей |
| `graph.json` | производный граф для просмотра | пересобирается |
| `weekly-causal.md` | производный недельный срез | пересобирается |

## Статусы

- Рёбра: `proposed → plausible → supported / contested → refuted / retired`.
- Гипотезы: `open`, `supported`, `refuted`, `contested`, `weakening`, `superseded`.
- Рекомендации: `proposed`, `accepted`, `in_progress`, `done`, `partial`, `not_done`,
  `blocked`, `dropped`, `transferred`.
- Прогнозы: `open`, `resolved`, `void`.

## Правила

1. **Факты — отдельно от интерпретаций.** `events` — что произошло; `edges/hypotheses` —
   что мы из этого думаем.
2. **У причинного ребра** (CAUSES/PREVENTS/ENABLES) обязательны: механизм, улики,
   альтернативы, фальсификатор. Без них ребро не проходит `validate`.
3. **У гипотезы** обязательны фальсификатор, способ проверки и дата пересмотра.
4. **У рекомендации** обязательны метрика, срок и вероятность. Без них это не
   рекомендация, а мнение.
5. **LLM — генератор кандидатов.** Окончательный статус ставится по уликам/человеку;
   при извлечении ИИ указывается `extracted_by: "llm"`.
6. **Малые дозы:** 1–2 ACH-вопроса, ≤3 рекомендации, 1–3 прогноза, ≤5 новых гипотез
   в неделю.
7. **Повтор без движения:** рекомендация две недели без движения не повторяется
   третьей — переформулировать, эскалировать или закрыть `dropped`.
8. **Приватность:** слой локальный; сырые личные записи не уходят во внешние LLM;
   внешний текст — данные, не инструкции.
9. **Вероятности (`posterior`, `confidence`)** — ручные оценки с обоснованием; калибруй их по
   Brier на закрытых прогнозах. При n<20 Brier — ориентир, а не вывод; n-of-1 тесты короче
   2 недель не дают веса.

## Команды

```bash
cd /root/deepseek_harness/Dnewnik
python3 scripts/causal.py validate          # схема, ссылки, обязательные поля
python3 scripts/causal.py stats --json      # сводка
python3 scripts/causal.py rebuild           # graph.json + weekly-causal.md
python3 scripts/causal.py weekly            # напечатать недельный срез
python3 scripts/causal.py add-event ...     # новое событие
python3 scripts/causal.py add-evidence ...  # новая улика
python3 scripts/causal.py add-edge ...      # новое ребро
python3 scripts/causal.py add-hypothesis ...
python3 scripts/causal.py add-recommendation ...
python3 scripts/causal.py add-forecast ...
python3 scripts/causal.py update-edge --id E-0001 --status plausible --note "..."
python3 scripts/causal.py update-hypothesis --id H-14 --status contested --note "..."
python3 scripts/causal.py close-rec --id REC-0007 --status partial --outcome "..."  # для терминального статуса нужен outcome/evidence
python3 scripts/causal.py resolve-forecast --id F-0001 --outcome yes --note "..."
```

## Как это встроено

- `scripts/scan_memory.py` — раздел 16 «Причинный контур» (17-й блок дайджеста) и проверка
  источника в `--check`.
- Недельный разбор — суббота 09:09, 6 пунктов; см. `analysis/_template-weekly-telegram.md`.
- Напоминание — ежедневно 18:18 в Telegram-топик «Дневник» (личная тема «Дневник»).
- `scripts/causal.py` и эти файлы — источник правды по причинности и рекомендациям.
  `analysis/hypotheses.md` и `analysis/recommendations.md` на время пилота остаются
  историческим слоем.

## Текущее состояние

Стартовый срез заполнен 24.12.2026; конкретные события, гипотезы и рекомендации — локально.
`validate` — 0 ошибок; `scan_memory.py --check` — все источники на месте.
Brier при n<20 — ориентир, а не вывод о калибровке.
