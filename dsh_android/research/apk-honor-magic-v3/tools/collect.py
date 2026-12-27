#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор официальных документов (тема: Android/DSH APK).

  python3 tools/collect.py --limit 20            # первые непрочитанные из standards.jsonl
  python3 tools/collect.py --all
  python3 tools/collect.py --ids std-000,std-055

Каждая страница: docs/<id>.json (мета) + docs/<id>.txt (текст); запись в sources.jsonl.
Дедупликация по URL (id — из standards.jsonl; для ссылок deepread — link-<slug>).
"""
import argparse, json, pathlib, re, sys, time, urllib.error, urllib.request, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, STD, SOURCES, DOCS, read_jsonl, append_jsonl, strip_html, title_of
from evidence import classify

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

def fetch(url, timeout=30):
    # 429/5xx и обрывы связи — временные: до трёх попыток с паузой
    # (Retry-After соблюдаем, если сервер его прислал). 403/404 не ретраим.
    last = None
    for attempt in range(1, 4):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,ru;q=0.8"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
                return r.geturl(), raw
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
            delay = 3 * attempt
            try:
                delay = max(delay, min(30, int(float(e.headers.get("Retry-After", "0")))))
            except Exception:
                pass
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = e
            if attempt == 3:
                raise
            time.sleep(2 * attempt)
    raise last

def save(page, sid, kind_hint="", extra=None):
    url = page["url"]
    try:
        final, raw = fetch(url)
    except Exception as e:  # noqa: BLE001
        return {"id": sid, "url": url, "ok": False, "error": f"{type(e).__name__}: {e}"[:200]}
    title = page.get("title") or title_of(raw)
    text = strip_html(raw)
    links = []
    try:
        from urllib.parse import urljoin, urlparse
        host = urlparse(final).netloc
        for m in re.finditer(r'href="([^"#]+)"', raw):
            try:
                l = urljoin(final, m.group(1).strip())
            except Exception:
                continue
            p = urlparse(l)
            if p.scheme not in ("http", "https") or p.netloc != host:
                continue
            if l not in links:
                links.append(l)
            if len(links) >= 60: break
    except Exception:
        links = []
    if not text.strip():
        return {"id": sid, "url": url, "ok": False, "error": "пустой текст"}
    kind, rank, flags = classify(title, url, page.get("kind") or kind_hint, text)
    rec = {"id": sid, "url": url, "final_url": final, "title": title,
           "org": (final.split("/")[2] if "://" in final else ""),
           "kind": kind, "rank": rank, "flags": flags,
           "date": page.get("date", ""), "chars": len(text), "links": links,
           "fetched_at": dt.datetime.now().isoformat(timespec="seconds"),
           "text": text[:300000]}
    if extra: rec.update(extra)
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / f"{sid}.txt").write_text(text, encoding="utf-8")
    meta = {k: v for k, v in rec.items() if k != "text"}
    (DOCS / f"{sid}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--ids", default="")
    ap.add_argument("--max-chars", type=int, default=300000)
    a = ap.parse_args()
    have = {r["id"] for r in read_jsonl(SOURCES)}
    pages = read_jsonl(STD)
    if a.ids:
        want = set(x.strip() for x in a.ids.split(","))
        pages = [p for p in pages if p["id"] in want]
    else:
        pages = [p for p in pages if p["id"] not in have]
        if not a.all and a.limit: pages = pages[:a.limit]
    ok = fail = 0
    for i, p in enumerate(pages, 1):
        rec = save(p, p["id"])
        if rec.get("ok") is False:
            fail += 1
            print(f"[{i}/{len(pages)}] FAIL {p['id']} {p['url']} — {rec['error']}")
            continue
        rec.pop("ok", None)
        rec["text"] = rec["text"][:a.max_chars]
        append_jsonl(SOURCES, [rec])
        ok += 1
        print(f"[{i}/{len(pages)}] {rec['kind']:9} {rec['chars']:6} зн. {p['id']} {rec['title'][:60]}")
    print(f"готово: собрано {ok}, ошибок {fail}, всего страниц {len(pages)}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
