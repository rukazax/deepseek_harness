#!/usr/bin/env python3
"""Компактная выжимка истории проекта из экспорта DeepSeek.

Использование:
    python3 scripts/retro.py --match speeddial [--out analysis/data/retro.md]

Собирает по каждому чату: заголовок, период, число сообщений, выборку запросов
владельца (первые, равномерно из середины, последние) и строки с признаками
трения (не работает, баг, ошибка, отклонили, проблема). Полный текст не выводит.
"""
from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

EXPORT_ROOT = Path("/var/lib/deepseek-export")
FRICTION = re.compile(
    r"не работает|не работают|баг|ошибк|отклонил|не могу|проблем|сломал|падает|зависа|"
    r"не запуска|не собира|отказ|жалоб|нагрузк|утечк",
    re.IGNORECASE,
)


def latest_export() -> Path:
    dirs = sorted(EXPORT_ROOT.glob("md-*"))
    return dirs[-1] if dirs else EXPORT_ROOT


def parse_chat(path: Path) -> dict:
    text = path.read_text("utf-8", "replace")
    head = text[:1200]
    title = "—"
    m = re.search(r"^# (.+)$", head, re.M)
    if m:
        title = m.group(1).strip()
    created = updated = ""
    m = re.search(r"создано: (\S+)", head)
    if m:
        created = m.group(1)[:16]
    m = re.search(r"обновлено: (\S+)", head)
    if m:
        updated = m.group(1)[:16]
    messages = []
    for part in re.split(r"^## \d+\. (user|assistant) — (\S+)", text, flags=re.M)[1:]:
        pass
    chunks = re.split(r"^## (\d+)\. (user|assistant) — (\S+)\s*$", text, flags=re.M)
    for i in range(1, len(chunks), 4):
        role = chunks[i + 1]
        ts = chunks[i + 2]
        body = chunks[i + 3].strip()
        messages.append({"role": role, "ts": ts, "text": body})
    return {"title": title, "created": created, "updated": updated, "messages": messages}


def summarize(path: Path) -> list[str]:
    chat = parse_chat(path)
    users = [m for m in chat["messages"] if m["role"] == "user"]
    out = [f"## {chat['title']}"]
    out.append(f"- период: {chat['created']} → {chat['updated']} · сообщений: {len(chat['messages'])}, запросов: {len(users)}")
    if not users:
        return out
    picks = []
    picks.extend(users[:2])
    if len(users) > 6:
        step = max(1, len(users) // 6)
        picks.extend(users[2:-2:step][:4])
    picks.extend(users[-2:])
    seen = set()
    for u in picks:
        key = u["text"][:80]
        if key in seen:
            continue
        seen.add(key)
        line = " ".join(u["text"].split())[:220]
        out.append(f"- {u['ts'][:16]}: {line}")
    friction = [u for u in users if FRICTION.search(u["text"])]
    if friction:
        out.append(f"- трение: {len(friction)} запросов с жалобами/ошибками, первый {friction[0]['ts'][:16]}, последний {friction[-1]['ts'][:16]}")
        for u in friction[:3]:
            out.append(f"  - {u['ts'][:16]}: {' '.join(u['text'].split())[:180]}")
    out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default="", help="подстрока в заголовке чата")
    ap.add_argument("--out", default="", help="файл для выжимки")
    a = ap.parse_args()
    root = latest_export()
    files = sorted(root.glob("*.md"))
    lines = [f"# Выжимка истории: {a.match or 'все чаты'}", f"Источник: {root}", ""]
    total = 0
    users_total = friction_total = full_total = check_total = 0
    for f in files:
        chat = parse_chat(f)
        norm = lambda x: re.sub(r"[\s_\-]+", "", x.lower())
        if a.match and norm(a.match) not in norm(chat["title"]):
            continue
        total += 1
        users = [m for m in chat["messages"] if m["role"] == "user"]
        users_total += len(users)
        friction_total += sum(1 for u in users if FRICTION.search(u["text"]))
        full_total += sum(1 for u in users if re.search(r"выведи полностью|выдай полностью", u["text"], re.I))
        check_total += sum(1 for u in users if "проверь работоспособность всех функций" in u["text"].lower())
        lines.extend(summarize(f))
    lines.insert(2, f"Чатов: {total}")
    if users_total:
        lines.insert(3, (
            f"Запросов: {users_total} · жалобы/ошибки: {friction_total} "
            f"({friction_total / users_total:.0%}) · «выдай файлы полностью»: {full_total} "
            f"({full_total / users_total:.0%}) · «проверь работоспособность»: {check_total}"
        ))
    text = "\n".join(lines)
    if a.out:
        Path(a.out).write_text(text, "utf-8")
        print(f"ok: {a.out} ({len(text)} символов, чатов {total})")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
