#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор по вендорам (фонд): официальные сайты организаций из vendors.jsonl.

  python3 tools/vendor_collect.py [--links-per-vendor 3] [--only honor,chromium]

Для каждого вендора: стартовая страница → org = имя вендора, + до N внутренних ссылок,
релевантных теме (webview, apk, accessibility, battery, permission, security, android, update, screen, fold).
Дубликаты по каноническому URL пропускаются (dedupe.py всё равно потом дочистит).
"""
import argparse, hashlib, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, read_jsonl, append_jsonl
from collect import save
from dedupe import canon

RELEVANT = re.compile(r"(android|webview|apk|accessib|battery|permission|security|update|screen|fold|developer|docs?|support|magic|health|sensor)", re.I)
SKIP = re.compile(r"(\.(pdf|zip|png|jpg|jpeg|svg|css|js|ico|woff2?)$|/(login|signin|signup|privacy-policy|terms)|[?&]hl=)", re.I)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--links-per-vendor", type=int, default=3)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    vendors = read_jsonl(BASE / "vendors.jsonl")
    if a.only:
        want = set(a.only.split(",")); vendors = [v for v in vendors if v["id"] in want]
    have = {canon(r.get("url","")) for r in read_jsonl(SOURCES)}
    added = fail = 0
    for v in vendors:
        rec = save({"url": v["url"], "title": "", "kind": ""}, "ven-" + v["id"])
        if rec.get("ok") is False:
            print("FAIL", v["id"], rec.get("error")); fail += 1; continue
        rec.pop("ok", None); rec["org"] = v["name"]; rec["text"] = rec["text"][:200000]
        append_jsonl(SOURCES, [rec]); have.add(canon(v["url"])); added += 1
        print(f"+ ven-{v['id']:12} {rec['kind']:9} {rec['chars']:6} {v['name']}")
        host = v["host"]
        links = []
        for l in (rec.get("links") or []):
            if host not in l or SKIP.search(l) or not RELEVANT.search(l): continue
            if canon(l) in have or l in links: continue
            links.append(l)
        for j, l in enumerate(links[:a.links_per_vendor]):
            hid = "vn-" + hashlib.sha1(l.encode()).hexdigest()[:10]
            r2 = save({"url": l, "title": "", "kind": ""}, hid)
            if r2.get("ok") is False:
                print("  fail", l[:80], "—", r2.get("error")); continue
            r2.pop("ok", None); r2["org"] = v["name"]; r2["text"] = r2["text"][:200000]
            append_jsonl(SOURCES, [r2]); have.add(canon(l)); added += 1
            print(f"   + {hid} {r2['kind']:9} {r2['chars']:6} {r2['title'][:55]}")
    print(f"вендоров: {len(vendors)}, добавлено: {added}, ошибок: {fail}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
