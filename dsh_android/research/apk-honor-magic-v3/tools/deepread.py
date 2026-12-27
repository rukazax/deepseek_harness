#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Глубокое чтение: полный текст страницы + переход по внутренним ссылкам.

  python3 tools/deepread.py --max-docs 10 --links-per-doc 5 --depth 1
  python3 tools/deepread.py --id std-000 --links-per-doc 10

Каждый документ → deepread/<id>/{meta.json,text.txt}; найденные релевантные ссылки
добавляются в sources.jsonl (id link-<hash>) и потом в индекс.
Глубина 0 = без ограничения (но всегда ограничено --max-docs/--links-per-doc на прогон).
"""
import argparse, hashlib, json, pathlib, re, sys, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, read_jsonl, append_jsonl
from collect import fetch, save

RELEVANT = re.compile(r"/(guide|develop|about|reference|media|jetpack|docs|build|training|studio)/", re.I)
SKIP = re.compile(r"(/intl/|[?&]hl=|\.(pdf|zip|png|jpg|svg|css|js)$|/sitemap|/search\?|#)", re.I)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-docs", type=int, default=10)
    ap.add_argument("--links-per-doc", type=int, default=5)
    ap.add_argument("--depth", type=int, default=1, help="0 = без ограничения")
    ap.add_argument("--id", default="")
    ap.add_argument("--force", action="store_true", help="перечитать уже обработанные документы")
    a = ap.parse_args()
    rows = read_jsonl(SOURCES)
    have_id = {r["id"] for r in rows}
    have_url = {r["url"] for r in rows}
    docs = [r for r in rows if r.get("links")]
    if not a.force:
        docs = [r for r in docs if not (BASE / "deepread" / r["id"] / "meta.json").exists()]
    if a.id: docs = [r for r in docs if r["id"] == a.id]
    out = BASE / "deepread"
    out.mkdir(exist_ok=True)
    added = 0; read = 0
    for src in docs[:a.max_docs]:
        d = out / src["id"]; d.mkdir(exist_ok=True)
        (d / "text.txt").write_text(src.get("text",""), encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({k:v for k,v in src.items() if k!="text"}, ensure_ascii=False, indent=1), encoding="utf-8")
        read += 1
        # ссылки: только релевантные разделы, без дублей
        links = []
        for l in (src.get("links") or []):
            if SKIP.search(l) or not RELEVANT.search(l): continue
            if l in have_url: continue
            links.append(l)
        for l in links[:a.links_per_doc]:
            hid = "link-" + hashlib.sha1(l.encode()).hexdigest()[:10]
            if hid in have_id: continue
            rec = save({"url": l, "title": "", "kind": ""}, hid)
            if rec.get("ok") is False:
                print("  fail", l, "—", rec.get("error")); continue
            rec.pop("ok", None)
            append_jsonl(SOURCES, [rec])
            have_id.add(hid); have_url.add(l); added += 1
            print(f"  + {hid} {rec['kind']:9} {rec['chars']:6} {l[:90]}")
    print(f"глубоко прочитано документов: {read}; добавлено ссылок: {added}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
