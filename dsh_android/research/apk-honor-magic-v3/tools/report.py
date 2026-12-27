#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сводка: DASHBOARD.md (объём, типы, флаги, темы, пробелы, качество) и STATE.md."""
import datetime as dt, json, pathlib, sqlite3, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, INDEX, read_jsonl

def main():
    src = read_jsonl(SOURCES)
    reg = read_jsonl(BASE / "registry.jsonl")
    std = read_jsonl(BASE / "standards.jsonl")
    topics = read_jsonl(BASE / "topics.jsonl")
    preds = read_jsonl(BASE / "predictions.jsonl")
    kinds = {}; orgs = {}; flagged = {}
    for r in src:
        kinds[r.get("kind","?")] = kinds.get(r.get("kind","?"),0)+1
        orgs[r.get("org","?")] = orgs.get(r.get("org","?"),0)+1
        for f in (r.get("flags") or []): flagged[f] = flagged.get(f,0)+1
    idx = 0
    if INDEX.exists():
        c = sqlite3.connect(INDEX)
        idx = c.execute("SELECT count(*) FROM fts").fetchone()[0]
        c.close()
    # покрытие тем: из topics.jsonl (поле sources считается tools/topics.py)
    gaps = [t["id"] for t in topics if not t.get("sources")]
    covered = len(topics) - len(gaps)
    unique_base = len({r.get("url","").split("?")[0] for r in src})
    org_count = len({r.get("org","") for r in src if r.get("org")})
    vendor_orgs = len({r.get("org","") for r in src if r.get("id","").startswith(("ven-","vn-")) and r.get("org")})
    covered110 = sum(1 for t in topics if t.get("sources",0) >= 110)
    deep = len([p for p in (BASE / "deepread").glob("*/text.txt")])
    recall = None
    rp = BASE / "bench" / "recall.json"
    if rp.exists(): recall = json.loads(rp.read_text(encoding="utf-8")).get("recall")
    runs = sorted((BASE / "runs").glob("*/summary.json"))
    lines = [f"# DASHBOARD · исследование Android/DSH APK · {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
             f"- Реестр организаций/проектов: **{len(reg)}** (цель ≥100)",
             f"- Организаций/вендоров с источниками: **{org_count}** (из них вендорских: **{vendor_orgs}**; цель ≥100)",
             f"- Темы: **{len(topics)}** (цель ≥20), с источниками: **{covered}**; со ≥110 источниками: **{covered110}/{len(topics)}**; стандарты/официальные доки в списке: **{len(std)}**",
             f"- Источников собрано: **{len(src)}** (уникальных базовых URL: **{unique_base}**); проиндексировано: **{idx}**; глубоко прочитано: **{deep}**",
             f"- recall@k: **{recall if recall is not None else '—'}**",
             f"- Предсказания: открытых **{sum(1 for p in preds if p.get('status')=='open')}**, закрытых **{sum(1 for p in preds if p.get('status')!='open')}**",
             f"- Прогонов записано: **{len(runs)}**", "",
             "## Типы источников", ""]
    for k, v in sorted(kinds.items(), key=lambda x: -x[1]): lines.append(f"- {k}: **{v}**")
    lines += ["", "## Домены (топ-10)", ""]
    for k, v in sorted(orgs.items(), key=lambda x: -x[1])[:10]: lines.append(f"- {k}: {v}")
    lines += ["", "## Пробелы по темам (нет источников)", ""]
    lines.append(", ".join(gaps) if gaps else "— (все темы закрыты)")
    lines += ["", "## Темы (источников)", ""]
    lines.append(", ".join(f"{t['id']}={t.get('sources',0)}" for t in topics))
    lines += ["", "## Флаги", ""]
    lines.append(", ".join(f"{k}: {v}" for k, v in flagged.items()) if flagged else "нет deprecated/revoked")
    (BASE / "DASHBOARD.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    state = [f"# STATE · APK-обёртка для Honor Magic V3 (Android/DSH)", "",
             f"Обновлено: {dt.datetime.now().isoformat(timespec='seconds')}", "",
             "## Инфраструктура", "",
             "- `registry.jsonl` — фонд организаций/вендоров/проектов",
             "- `topics.jsonl` — матрица тем (26)",
             "- `standards.jsonl` — официальные документы",
             "- `sources.jsonl` — собранные источники; `index/index.sqlite` — FTS5",
             "- `docs/` — тексты; `deepread/` — глубокое чтение; `bench/` — recall@k",
             "- `predictions.jsonl` — проверяемые предсказания; `runs/` — протоколы прогонов с мониторингом",
             "- `vendors.jsonl` — вендоры для фонда; `duplicates.jsonl` — отброшенные дубли по URL",
             "", "## Приоритеты полного прогона", "",
             "1. Фонд по организациям: собрать по разным вендорам (не только developer.android.com).",
             "2. Глубина по темам: каждая тема должна иметь источники (цель ≥110 в полном прогоне).",
             "3. recall@5 ≥ 0.85 (эталонные вопросы в bench/questions.jsonl).",
             "4. Память: значимое — в kb и LightRAG; артефакты — в books.",
             "5. Очередь: x1o-study-lock acquire/release, код 3 — ждать 10–15 минут.",
             "", "## Последнее состояние", "",
             f"- источников: {len(src)}; в индексе: {idx}; глубоко: {deep}; тем: {len(topics)}; реестр: {len(reg)}",
             f"- recall: {recall if recall is not None else '—'}",
             "- следующий шаг: полный прогон — расширить фонд (≥100 организаций × 100 документов), темы до ≥110 источников,",
             "  закрыть пробелы, новые утверждения — в kb с источником, отчёт владельцу в чат", ""]
    (BASE / "STATE.md").write_text("\n".join(state), encoding="utf-8")
    print(f"report: источников {len(src)}, в индексе {idx}, deep {deep}, recall {recall}, пробелов {len(gaps)}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
