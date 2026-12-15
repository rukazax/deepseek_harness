#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Индекс источников темы (SQLite FTS5) с типом и уровнем доверия.

  python3 tools/litdb.py index                # переиндексировать sources.jsonl (идемпотентно)
  python3 tools/litdb.py search "foreground service type" [--limit 10]
  python3 tools/litdb.py stats
  python3 tools/litdb.py rebuild

Ранжирование: bm25 (меньше — лучше) + rank*0.5 − бонус за совпадение в заголовке.
"""
import argparse, json, pathlib, sqlite3, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, INDEX, read_jsonl

def _db():
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(INDEX)
    c.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
        id UNINDEXED, url UNINDEXED, title, body, org, kind UNINDEXED,
        lvl UNINDEXED, flags UNINDEXED, date UNINDEXED)""")
    c.execute("CREATE TABLE IF NOT EXISTS meta (id TEXT PRIMARY KEY, url TEXT, title TEXT, org TEXT, kind TEXT, lvl INTEGER, flags TEXT, chars INTEGER)")
    return c

def _row(r):
    return (r["id"], r.get("url",""), r.get("title",""), r.get("text","")[:200000],
            r.get("org",""), r.get("kind",""), int(r.get("rank",9)),
            ",".join(r.get("flags") or []), r.get("date",""))

def cmd_index(a):
    rows = read_jsonl(SOURCES)
    c = _db()
    have = {x[0] for x in c.execute("SELECT id FROM meta")}
    new = [r for r in rows if r["id"] not in have]
    for r in new:
        c.execute("INSERT INTO fts VALUES (?,?,?,?,?,?,?,?,?)", _row(r))
        c.execute("INSERT OR REPLACE INTO meta VALUES (?,?,?,?,?,?,?,?)",
                  (r["id"], r.get("url",""), r.get("title",""), r.get("org",""), r.get("kind",""),
                   int(r.get("rank",9)), ",".join(r.get("flags") or []), r.get("chars",0)))
    c.commit()
    n = c.execute("SELECT count(*) FROM fts").fetchone()[0]
    c.close()
    print(f"источников: {len(rows)}, новых в индексе: {len(new)}, всего в индексе: {n}")
    return 0

def cmd_rebuild(a):
    if INDEX.exists(): INDEX.unlink()
    return cmd_index(a)

def _words(q):
    return [w for w in "".join(ch if (ch.isalnum() or ch in "-_.") else " " for ch in q).split() if len(w) > 2]

def search(query, limit=10, c=None):
    c = c or _db()
    words = _words(query)
    if not words: return []
    def run(joiner):
        expr = joiner.join('"%s"*' % w for w in words)
        try:
            return c.execute("SELECT id,url,title,org,kind,lvl,flags,bm25(fts) AS b FROM fts WHERE fts MATCH ? LIMIT 200", (expr,)).fetchall()
        except sqlite3.OperationalError:
            return []
    rows = run(" AND ")
    if len(rows) < max(3, limit // 3):
        seen = {r[0] for r in rows}
        for r in run(" OR "):
            if r[0] not in seen:
                rows.append(r); seen.add(r[0])
    scored = []
    for id_, url, title, org, kind, rank, flags, b in rows:
        tl = (title or "").lower()
        hits = sum(1 for w in words if w.lower() in tl)
        score = b + int(rank or 9) * 0.5 - hits * 0.8
        scored.append((score, id_, url, title, org, kind, rank, flags, b, hits))
    scored.sort(key=lambda x: x[0])
    return scored[:limit]

def cmd_search(a):
    for s in search(a.query, a.limit):
        score, id_, url, title, org, kind, rank, flags, b, hits = s
        print(f"{id_} | {kind}({rank}) | {org} | score={score:.2f} bm25={b:.2f} title={hits}")
        print(f"   {title}")
        print(f"   {url}")
    return 0

def cmd_stats(a):
    rows = read_jsonl(SOURCES)
    by_kind = {}
    by_org = {}
    flags = {}
    for r in rows:
        by_kind[r.get("kind","?")] = by_kind.get(r.get("kind","?"),0)+1
        by_org[r.get("org","?")] = by_org.get(r.get("org","?"),0)+1
        for f in r.get("flags") or []: flags[f] = flags.get(f,0)+1
    print("источников:", len(rows))
    print("по типу:", ", ".join(f"{k}:{v}" for k,v in sorted(by_kind.items(), key=lambda x:-x[1])))
    print("по домену:", ", ".join(f"{k}:{v}" for k,v in sorted(by_org.items(), key=lambda x:-x[1])[:8]))
    if flags: print("флаги:", flags)
    if INDEX.exists():
        c = sqlite3.connect(INDEX)
        print("в индексе:", c.execute("SELECT count(*) FROM fts").fetchone()[0])
        c.close()
    return 0

def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index").set_defaults(f=cmd_index)
    sub.add_parser("rebuild").set_defaults(f=cmd_rebuild)
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--limit", type=int, default=10); s.set_defaults(f=cmd_search)
    sub.add_parser("stats").set_defaults(f=cmd_stats)
    a = ap.parse_args(); return a.f(a)

if __name__ == "__main__":
    sys.exit(main())
