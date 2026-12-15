#!/usr/bin/env python3
import json, pathlib, re, html
BASE = pathlib.Path(__file__).resolve().parent.parent
SOURCES = BASE / "sources.jsonl"
STD = BASE / "standards.jsonl"
DOCS = BASE / "docs"
INDEX = BASE / "index" / "index.sqlite"

def read_jsonl(p):
    if not p.exists(): return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln: continue
        try: out.append(json.loads(ln))
        except Exception: pass
    return out

def append_jsonl(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")

def strip_html(raw):
    txt = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<!--.*?-->", " ", txt, flags=re.S)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()

def title_of(raw):
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if not m: return ""
    t = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    return re.sub(r"\s*[|·—]\s*(Android Developers|Android|Google Play.*)$", "", t).strip()
