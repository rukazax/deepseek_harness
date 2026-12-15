#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Привязка источников к темам (теги по ключевым словам) и подсчёт покрытия.

  python3 tools/topics.py            # обновляет topics.jsonl (поле sources) и topics_map.json
"""
import json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, read_jsonl, SOURCES

STOP = {"android","app","apps","api","use","using","the","and","for","to","with","how","when",
        "google","play","app","docs","overview","guide","reference","your","from","into",
        "this","that","which","what","are","is","on","in","of","a","an","or","not","set","settings"}

def toks(text):
    low = (text or "").lower()
    out = set()
    for w in re.findall(r"[a-z][a-z0-9_]{2,}", low):
        out.add(w)
        if "_" in w:                      # boot_completed → boot, completed; type_step_counter → step, counter
            out.update(x for x in w.split("_") if len(x) > 2)
    return {w for w in out if w not in STOP}

def main():
    topics = read_jsonl(BASE / "topics.jsonl")
    sources = read_jsonl(SOURCES)
    for s in sources:
        s["_tt"] = toks(s.get("title", ""))
        s["_tx"] = toks((s.get("text", "") or "")[:300000])
    tmap = {}
    for i, t in enumerate(topics):
        kw = toks(t["title"] + " " + " ".join(t.get("queries", [])))
        # убираем слишком общие слова
        kw = {k for k in kw if k not in {"release","notes","androidx","requirements"}}
        assigned = []
        for s in sources:
            title_hits = kw & s["_tt"]
            text_hits = kw & s["_tx"]
            # тема засчитывается, если совпало 2+ ключевых слова (или 1 в заголовке при 2 в тексте)
            if len(title_hits) >= 2 or (len(title_hits) >= 1 and len(text_hits) >= 2) or len(text_hits) >= 3:
                assigned.append({"id": s["id"], "score": len(title_hits)*3 + len(text_hits)})
        assigned.sort(key=lambda x: -x["score"])
        t["sources"] = len(assigned)
        tmap[t["id"]] = [a["id"] for a in assigned[:200]]
    (BASE / "topics.jsonl").write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in topics) + "\n", encoding="utf-8")
    (BASE / "topics_map.json").write_text(json.dumps(tmap, ensure_ascii=False, indent=1), encoding="utf-8")
    gaps = [t["id"] for t in topics if not t["sources"]]
    print("покрытие тем:", ", ".join(f"{t['id']}={t['sources']}" for t in topics))
    print("без источников:", len(gaps), "→", ", ".join(gaps) if gaps else "—")
    return 0

if __name__ == "__main__":
    sys.exit(main())
