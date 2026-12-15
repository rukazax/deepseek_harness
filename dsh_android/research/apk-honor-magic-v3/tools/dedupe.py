#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Дедупликация источников по каноническому URL.

  python3 tools/dedupe.py [--dry]

canonical = схема+хост в нижнем регистре, без query/fragment и хвостового слэша.
Локализации (?hl=zh-cn, ?hl=ar…) и одинаковые страницы с параметрами считаются дублями.
Оставляем одну запись (предпочтение: std-*, без ?hl=, самый длинный текст), остальные —
в duplicates.jsonl с полем dup_of.
"""
import argparse, collections, json, pathlib, sqlite3, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, INDEX, read_jsonl

def canon(url: str) -> str:
    u = (url or "").strip().lower()
    for sep in ("#", "?"):
        if sep in u: u = u.split(sep, 1)[0]
    u = u.rstrip("/")
    if u.startswith("https://www."): u = "https://" + u[12:]
    if u.startswith("http://"): u = "https://" + u[7:]
    return u

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dry", action="store_true"); a = ap.parse_args()
    rows = read_jsonl(SOURCES)
    groups = collections.defaultdict(list)
    for r in rows: groups[canon(r.get("url",""))].append(r)
    keep, dups = [], []
    for c, items in groups.items():
        def score(r):
            return (0 if r["id"].startswith("std-") else 1,
                    1 if "hl=" in r.get("url","") else 0,
                    -len(r.get("text","")))
        items.sort(key=score)
        keep.append(items[0])
        for it in items[1:]:
            it = dict(it); it["dup_of"] = items[0]["id"]; it.pop("text", None); dups.append(it)
    print(f"было {len(rows)}, уникальных {len(keep)}, дублей {len(dups)}")
    if a.dry: return 0
    SOURCES.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in keep) + "\n", encoding="utf-8")
    (BASE / "duplicates.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in dups) + "\n", encoding="utf-8")
    if INDEX.exists(): INDEX.unlink()
    import litdb
    litdb.cmd_index(None)
    print("индекс пересобран")
    return 0

if __name__ == "__main__":
    sys.exit(main())
