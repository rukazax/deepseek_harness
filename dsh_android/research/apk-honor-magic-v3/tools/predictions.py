#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Журнал проверяемых предсказаний гипотез (predictions.jsonl).

  python3 tools/predictions.py add "гипотеза" --test "как проверить" --due 2026-12-25
  python3 tools/predictions.py list
  python3 tools/predictions.py check <id> --result "подтвердилось|опровергнуто" --note "..."
"""
import argparse, datetime as dt, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, read_jsonl, append_jsonl

P = BASE / "predictions.jsonl"

def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("add"); a1.add_argument("hypothesis"); a1.add_argument("--test", default=""); a1.add_argument("--due", default="")
    sub.add_parser("list")
    c = sub.add_parser("check"); c.add_argument("id"); c.add_argument("--result", required=True); c.add_argument("--note", default="")
    a = ap.parse_args()
    rows = read_jsonl(P)
    if a.cmd == "add":
        pid = f"P-{len(rows)+1:03d}"
        append_jsonl(P, [{"id": pid, "hypothesis": a.hypothesis, "test": a.test, "due": a.due,
                          "status": "open", "created": dt.datetime.now().isoformat(timespec="seconds")}])
        print("добавлено:", pid)
    elif a.cmd == "list":
        for r in rows: print(r["id"], "|", r.get("status","?"), "|", r.get("hypothesis","")[:90])
    else:
        changed = False
        for r in rows:
            if r["id"] == a.id:
                r["status"] = a.result; r["note"] = a.note; r["checked"] = dt.datetime.now().isoformat(timespec="seconds")
                changed = True
        if changed:
            P.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
            print("обновлено:", a.id, a.result)
        else:
            print("не найдено:", a.id); return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
