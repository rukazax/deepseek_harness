#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recall@k на эталонных вопросах: есть ли ожидаемый источник в топ-k.

  python3 tools/bench.py [--k 5]
  bench/questions.jsonl: {"q": "...", "expect": ["/reference/android/app/Service", "Service API"]}
"""
import argparse, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, read_jsonl
import litdb

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", default=str(BASE / "bench" / "recall.json"))
    a = ap.parse_args()
    qs = read_jsonl(BASE / "bench" / "questions.jsonl")
    c = litdb._db()
    results = []
    hits = 0
    for i, item in enumerate(qs, 1):
        rows = litdb.search(item["q"], a.k, c)
        ok = False
        for sc, id_, url, title, org, kind, rank, flags, b, th in rows:
            blob = (url or "") + " " + (title or "")
            if any(e.lower() in blob.lower() for e in item.get("expect", [])):
                ok = True; break
        hits += 1 if ok else 0
        results.append({"q": item["q"], "expect": item.get("expect", []), "hit": ok,
                        "top": [{"id": r[1], "title": r[3], "url": r[2]} for r in rows]})
        print(("OK  " if ok else "MISS"), item["q"][:70])
    recall = hits / len(qs) if qs else 0.0
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text(json.dumps({"k": a.k, "n": len(qs), "hits": hits,
                                               "recall": round(recall, 3), "results": results},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"recall@{a.k}: {hits}/{len(qs)} = {recall:.2f}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
