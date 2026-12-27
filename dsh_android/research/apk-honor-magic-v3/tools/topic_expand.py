#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добор источников по темам через DeepSeek Search API (локальный прокси 8091).

  python3 tools/topic_expand.py --target 110 --max-new-per-topic 80 --count 50

Для каждой темы ниже цели: запросы из topics.jsonl (queries + extra_queries) →
поиск → фильтр доменов/релевантности → скачивание страниц в docs/ → sources.jsonl.
Каждый источник получает topic_hint. Дубликаты по каноническому URL пропускаются.
"""
import argparse, concurrent.futures, hashlib, json, pathlib, sys, time, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, read_jsonl, append_jsonl
from collect import save
from dedupe import canon
from topics import toks

SEARCH = "http://127.0.0.1:8091/search"
TRUSTED = {
    "developer.android.com", "source.android.com", "android.googlesource.com",
    "chromium.googlesource.com", "r8.googlesource.com", "android-developers.googleblog.com",
    "chromereleases.googleblog.com", "developer.chrome.com", "support.google.com",
    "play.google.com", "mas.owasp.org", "owasp.org", "nvd.nist.gov", "csrc.nist.gov",
    "www.w3.org", "w3.org", "www.whatwg.org", "whatwg.org", "www.ietf.org", "ietf.org",
    "github.com", "stackoverflow.com", "kotlinlang.org", "docs.flutter.dev", "reactnative.dev",
    "developer.huawei.com", "developer.honor.com", "developer.samsung.com",
    "developer.oppo.com", "developer.vivo.com", "dev.mi.com", "developer.qualcomm.com",
    "developer.mediatek.com", "developer.arm.com", "www.honor.com", "consumer.huawei.com",
    "www.samsung.com", "www.mi.com", "www.oneplus.com", "www.oppo.com", "www.vivo.com",
    "www.realme.com", "googleprojectzero.blogspot.com", "security.googleblog.com",
}
MIRRORS = {
    "developer.android.google.cn": "developer.android.com",
    "source.android.google.cn": "source.android.com",
    "android-dot-devsite-v2-prod.appspot.com": "developer.android.com",
}

def normalize(url):
    url = (url or "").split("#", 1)[0]
    p = urllib.parse.urlparse(url)
    host = MIRRORS.get(p.netloc, p.netloc)
    return urllib.parse.urlunparse((p.scheme, host, p.path, "", "", ""))

def search(query, count):
    q = urllib.parse.urlencode({"q": query, "count": count})
    with urllib.request.urlopen(SEARCH + "?" + q, timeout=90) as r:
        return json.load(r)

def relevance(item, kw):
    probe = ((item.get("title") or "") + " " + (item.get("url") or "")).lower()
    hits = sum(1 for w in kw if w in probe)
    return hits

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=110)
    ap.add_argument("--max-new-per-topic", type=int, default=80)
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--topics", default="")
    a = ap.parse_args()
    topics = read_jsonl(BASE / "topics.jsonl")
    current = {r.get("url", "") for r in []}
    have = {canon(r.get("url", "")) for r in read_jsonl(SOURCES)}
    want = set(x for x in a.topics.split(",") if x)
    outdir = BASE / "runs" / ("topic-expand-" + time.strftime("%Y%m%d-%H%M%S"))
    outdir.mkdir(parents=True, exist_ok=True)
    log = []
    selected = []  # (topic, item)
    for t in topics:
        if want and t["id"] not in want: continue
        if t.get("sources", 0) >= a.target and not want: continue
        kw = toks(t["title"] + " " + " ".join(t.get("queries", []) + t.get("extra_queries", [])))
        qs = list(dict.fromkeys(t.get("queries", []) + t.get("extra_queries", [])))
        cands = []
        for q in qs:
            try:
                res = search(q, a.count)
            except Exception as e:
                log.append({"topic": t["id"], "query": q, "error": str(e)[:200]})
                continue
            for it in res:
                u = normalize(it.get("url", ""))
                if not u.startswith("http"): continue
                host = urllib.parse.urlparse(u).netloc.lower()
                if host not in TRUSTED: continue
                c = canon(u)
                if c in have: continue
                if any(c == canon(x[1]["url"]) for x in selected): continue
                if relevance(it, kw) < 1: continue
                cands.append({"url": u, "title": it.get("title", ""), "query": q})
        # dedupe within topic by canonical URL
        seen = set(); uniq = []
        for c in cands:
            cu = canon(c["url"])
            if cu in seen: continue
            seen.add(cu); uniq.append(c)
        uniq = uniq[:a.max_new_per_topic]
        log.append({"topic": t["id"], "queries": len(qs), "candidates": len(uniq), "current": t.get("sources", 0)})
        print(f"{t['id']}: было {t.get('sources',0)}, кандидатов {len(uniq)} (запросов {len(qs)})")
        for c in uniq: selected.append((t["id"], c))
        if not a.dry:
            time.sleep(0.2)
    if a.dry:
        print("dry run: кандидатов всего", len(selected))
        return 0
    def work(pair):
        topic, c = pair
        sid = "tp-" + hashlib.sha1(c["url"].encode()).hexdigest()[:10]
        rec = save({"url": c["url"], "title": c.get("title", ""), "kind": ""}, sid)
        return topic, c, sid, rec
    added = fail = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for topic, c, sid, rec in ex.map(work, selected):
            if rec.get("ok") is False:
                fail += 1
                log.append({"topic": topic, "url": c["url"], "error": rec.get("error")})
                continue
            rec.pop("ok", None)
            rec["topic_hint"] = topic
            append_jsonl(SOURCES, [rec])
            added += 1
    for p in log:
        if "topic" in p: print(p)
    (outdir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"добавлено {added}, ошибок {fail}; журнал {outdir}/log.json")
    return 0

if __name__ == "__main__":
    sys.exit(main())
