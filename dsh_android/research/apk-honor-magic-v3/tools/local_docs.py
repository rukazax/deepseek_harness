#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Свои документы проекта DSH для темы «dsh-integration» (код, архитектура, адаптер)."""
import datetime as dt, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import BASE, SOURCES, read_jsonl, append_jsonl

ROOT = pathlib.Path('/root/deepseek_harness/dsh_android')
FILES = [
    ('local-readme', ROOT / 'README.md', 'README приложения DSH Android'),
    ('local-arch', ROOT / 'docs' / 'ARCHITECTURE.md', 'Архитектура DSH Android'),
    ('local-adapt', ROOT / 'assets' / 'android-adapt.js', 'Адаптер android-adapt.js'),
    ('local-main', ROOT / 'java' / 'ru' / 'x1o' / 'dsh' / 'MainActivity.java', 'MainActivity.java'),
    ('local-control', ROOT / 'java' / 'ru' / 'x1o' / 'dsh' / 'ControlService.java', 'ControlService.java'),
    ('local-a11y', ROOT / 'java' / 'ru' / 'x1o' / 'dsh' / 'AccessibilityAgent.java', 'AccessibilityAgent.java'),
]

def main():
    have = {r['id'] for r in read_jsonl(SOURCES)}
    added = 0
    for sid, path, title in FILES:
        if sid in have or not path.exists(): continue
        text = path.read_text(encoding='utf-8', errors='replace')[:200000]
        rec = {"id": sid, "url": "file://" + str(path), "title": title,
               "org": "DSH Android (свой проект)", "kind": "experiment", "rank": 5,
               "flags": [], "chars": len(text), "links": [],
               "fetched_at": dt.datetime.now().isoformat(timespec="seconds"), "text": text}
        append_jsonl(SOURCES, [rec]); added += 1
        print('+', sid, len(text))
    print('локальных документов добавлено:', added)
    return 0

if __name__ == "__main__":
    sys.exit(main())
