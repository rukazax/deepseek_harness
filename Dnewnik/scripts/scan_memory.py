#!/usr/bin/env python3
"""Сканер памяти проекта «Дневник».

Собирает агрегат по всем доступным источникам памяти на x1o.ru:
  * ctxdb (история чатов DSH: chunks, задачи, термины);
  * сессии DSH (все рабочие пространства, zstd-журналы);
  * операционный контур (board / artefacts / decisions);
  * база знаний (claims.jsonl);
  * LightRAG (граф памяти, /stats);
  * импорты памяти платформ (ChatGPT / Claude / Kimi / Qwen / Z.ai);
  * экспорт истории DeepSeek;
  * исследовательские отчёты /var/www/drupal/research;
  * навыки autoharness.

Пишет два файла в analysis/data/: <дата>.json (сырые данные) и <дата>.md (сводка).
Только чтение источников; запись — лишь в каталог проекта.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "analysis" / "data"

SESSIONS_ROOT = Path("/root/.dsh/sessions")
WORKSPACE_JSON = Path("/root/.dsh/storages/workspace.json")
CTXDB = Path("/root/.dsh/memory/ctxdb.sqlite")
SYSTEM_DIR = Path("/var/lib/dsh-system")
CLAIMS = Path("/var/lib/dsh-knowledge/claims.jsonl")
KNOWLEDGE = Path("/var/lib/dsh-knowledge")
LIGHTRAG_URL = "http://127.0.0.1:9621/stats"
EXPORT_ROOT = Path("/var/lib/deepseek-export")
_EXPORT_FALLBACK = Path("/root/ka_baza/knowledge")
DS_EXPORT = Path("/var/lib/deepseek-export/md-2026-12-09")
RESEARCH = Path("/var/www/drupal/research")
SKILLS = Path("/root/.dsh/skills")
CAUSAL = ROOT / "analysis" / "causal"


def ts_to_dt(ms: float | None) -> str:
    if not ms:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ms / 1000))


def iso_to_dt(ts: str | None) -> str:
    if not ts:
        return "—"
    ts = ts.replace("Z", "+00:00")
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))))
    except Exception:
        return ts[:16].replace("T", " ")


# ---------------------------------------------------------------- ctxdb
def scan_ctxdb() -> dict:
    import sqlite3

    out: dict = {"ok": False}
    try:
        c = sqlite3.connect(f"file:{CTXDB}?mode=ro", uri=True)
        out["ok"] = True
        out["chunks_total"] = c.execute("select count(*) from chunks").fetchone()[0]
        kinds = c.execute("select kind, count(*) from chunks group by kind order by 2 desc").fetchall()
        out["kinds"] = {k: n for k, n in kinds}
        projs = c.execute(
            "select project, count(*), min(ts), max(ts) from chunks group by project order by 2 desc"
        ).fetchall()
        out["projects"] = [
            {"project": p, "chunks": n, "first": ts_to_dt(a), "last": ts_to_dt(b), "first_ms": a, "last_ms": b}
            for p, n, a, b in projs
        ]
        # активность по дням за последние 30 дней
        days = c.execute(
            "select date(ts/1000, 'unixepoch', 'localtime') d, count(*) from chunks "
            "group by d order by d desc limit 30"
        ).fetchall()
        out["days"] = [{"date": d, "chunks": n} for d, n in days]
        # последние запросы владельца по каждому проекту — о чём шла работа
        recent = c.execute(
            "select project, text from chunks where kind='chat_user' order by ts desc limit 500"
        ).fetchall()
        by_proj: dict[str, list[str]] = {}
        for proj, txt in recent:
            if not txt:
                continue
            head = txt.lstrip()
            if head.startswith("<goal_round>") or head.startswith("You are the reflector"):
                continue
            lst = by_proj.setdefault(proj or "—", [])
            if len(lst) < 3:
                lst.append(" ".join(txt.split())[:220])
        out["last_requests"] = by_proj
        # жизнь фронтов: сколько дней работали и сколько молчат
        now_ms = time.time() * 1000
        out["fronts"] = [
            {
                "project": p_["project"],
                "chunks": p_["chunks"],
                "first": p_["first"],
                "last": p_["last"],
                "days_silent": int((now_ms - p_["last_ms"]) / 86400000) if p_.get("last_ms") else None,
            }
            for p_ in out["projects"]
        ]
        # чем закончился фронт: последний ответ и признаки завершения
        done_re = re.compile(
            r"цель закрыта|заверш[её]н|завершена|релиз|опубликован|готово|сделано|✅", re.IGNORECASE
        )
        for f in out["fronts"]:
            if (f.get("days_silent") or 0) < 7:
                continue
            row = c.execute(
                "select text from chunks where project=? and kind='chat_assistant' order by ts desc limit 1",
                (f["project"],),
            ).fetchone()
            txt = " ".join((row[0] or "").split()) if row else ""
            f["last_assistant"] = txt[:220]
            f["completed"] = bool(done_re.search(txt[:400])) if txt else False
        # частые термины памяти
        terms = c.execute("select term, count from mh_terms order by count desc limit 40").fetchall()
        out["terms"] = [{"term": t, "count": n} for t, n in terms]
        # задачи из памяти
        try:
            tasks = c.execute("select count(*) from tasks").fetchone()[0]
            out["tasks_in_memory"] = tasks
        except Exception:
            out["tasks_in_memory"] = None
    except Exception as e:
        out["error"] = str(e)
    return out


# ---------------------------------------------------------------- sessions
def _session_lines(path: Path):
    try:
        raw = subprocess.run(["zstd", "-dc", str(path)], capture_output=True, timeout=120).stdout
    except Exception:
        return []
    for line in raw.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except Exception:
            continue


def scan_sessions() -> dict:
    out: dict = {"ok": False, "sessions": [], "by_workspace": {}}
    if not SESSIONS_ROOT.exists():
        return out
    out["ok"] = True
    for ws_dir in sorted(SESSIONS_ROOT.iterdir()):
        if not ws_dir.is_dir():
            continue
        ws_name = ws_dir.name
        ws = {"sessions": 0, "user_turns": 0, "assistant_msgs": 0, "tokens": 0, "last": None, "last_ms": 0, "items": []}
        for sdir in sorted(ws_dir.iterdir()):
            if not sdir.is_dir():
                continue
            f = sdir / "session.v4.jsonl.zstd"
            if not f.exists():
                continue
            created = cwd = title = None
            user_msgs: list[dict] = []
            assistants = 0
            tokens = 0
            last_ts = None
            for ev in _session_lines(f):
                t = ev.get("type")
                tm = ev.get("time")
                if tm:
                    last_ts = tm
                if t == "session":
                    created = ev.get("createdAt")
                    cwd = ev.get("cwd")
                elif t == "session/title":
                    d = ev.get("data") or {}
                    title = d.get("title") or d.get("val") or title
                elif t == "user/message":
                    d = ev.get("data") or {}
                    src = (d.get("source") or {}).get("kind")
                    if src not in ("user", "scheduled", None):
                        continue
                    txt = " ".join(
                        p.get("text", "") for p in (d.get("content") or []) if isinstance(p, dict)
                    ).strip()
                    if txt:
                        user_msgs.append({"ts": tm, "text": txt})
                elif t == "assistant/message":
                    assistants += 1
                    d = ev.get("data") or {}
                    u = d.get("usage") or {}
                    tokens += int(u.get("outputTokens") or 0)
            item = {
                "workspace": ws_name,
                "session": sdir.name,
                "created": ts_to_dt(created),
                "cwd": cwd,
                "title": title,
                "user_turns": len(user_msgs),
                "assistant_msgs": assistants,
                "tokens_out": tokens,
                "last": ts_to_dt(last_ts),
                "last_ms": last_ts,
                "prompts": [{"ts": ts_to_dt(m["ts"]), "text": m["text"][:300]} for m in user_msgs[:6]],
            }
            ws["sessions"] += 1
            ws["user_turns"] += len(user_msgs)
            ws["assistant_msgs"] += assistants
            ws["tokens"] += tokens
            if last_ts and last_ts > ws["last_ms"]:
                ws["last_ms"] = last_ts
            ws["items"].append(item)
        for it in ws["items"]:
            pass
        ws["last"] = ts_to_dt(ws.get("last_ms"))
        ws.pop("last_ms", None)
        out["by_workspace"][ws_name] = {k: v for k, v in ws.items() if k != "items"}
        out["sessions"].extend(ws["items"])
    out["sessions"].sort(key=lambda s: s.get("last_ms") or 0, reverse=True)
    return out


# ---------------------------------------------------------------- контур
def scan_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text("utf-8", "replace").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def scan_contour() -> dict:
    def latest_by_id(rows: list[dict]) -> list[dict]:
        """jsonl дописывается: оставляем последнюю запись по каждому id."""
        by_id: dict[str, dict] = {}
        for r in rows:
            key = r.get("id") or r.get("path") or str(len(by_id))
            by_id[key] = r
        return list(by_id.values())

    board = latest_by_id(scan_jsonl(SYSTEM_DIR / "board.jsonl"))
    dec = latest_by_id(scan_jsonl(SYSTEM_DIR / "decisions.jsonl"))
    art = scan_jsonl(SYSTEM_DIR / "artefacts.jsonl")
    status = Counter(t.get("status") for t in board)
    return {
        "ok": True,
        "board": {
            "total": len(board),
            "by_status": dict(status),
            "tasks": [
                {
                    "id": t.get("id"),
                    "status": t.get("status"),
                    "title": (t.get("title") or "")[:160],
                    "created": iso_to_dt(t.get("created")),
                    "updated": iso_to_dt(t.get("updated")),
                }
                for t in board[-40:]
            ],
        },
        "decisions": {
            "total": len(dec),
            "questions": [
                {
                    "id": d.get("id"),
                    "q": (d.get("question") or "")[:160],
                    "mode": d.get("mode"),
                    "answer": str(d.get("answer"))[:160],
                    "ts": iso_to_dt(d.get("ts")),
                }
                for d in dec[-20:]
            ],
        },
        "artefacts": {
            "total": len(art),
            "kinds": dict(Counter(a.get("kind") for a in art)),
            "items": [
                {"id": a.get("id"), "path": a.get("path"), "kind": a.get("kind"), "task": a.get("task")}
                for a in art[-20:]
            ],
        },
    }


# ---------------------------------------------------------------- причинный контур
def scan_causal() -> dict:
    """Сводка Causal Ledger и его «долгов»: что не проверено, не обосновано, просрочено."""
    today = time.strftime("%Y-%m-%d")
    try:
        hyp = json.loads((CAUSAL / "hypotheses.json").read_text("utf-8")).get("hypotheses", [])
        events = scan_jsonl(CAUSAL / "events.jsonl")
        evidence = scan_jsonl(CAUSAL / "evidence.jsonl")
        edges = scan_jsonl(CAUSAL / "edges.jsonl")
        recs = scan_jsonl(CAUSAL / "recommendations.jsonl")
        forecasts = scan_jsonl(CAUSAL / "forecasts.jsonl")
    except Exception as e:
        return {"ok": False, "error": str(e)}

    def missing_edge(e: dict) -> list[str]:
        out = []
        if e.get("type") in {"CAUSES", "PREVENTS", "ENABLES"}:
            if not e.get("mechanism"):
                out.append("механизм")
            if not e.get("alternatives"):
                out.append("альтернативы")
            if not e.get("evidence_ids"):
                out.append("улики")
            if not e.get("falsifier"):
                out.append("фальсификатор")
        return out

    resolved = [f for f in forecasts if f.get("status") == "resolved" and f.get("brier") is not None]
    brier = round(sum(float(f["brier"]) for f in resolved) / len(resolved), 4) if resolved else None
    return {
        "ok": True,
        "stats": {
            "entities": len(json.loads((CAUSAL / "entities.json").read_text("utf-8")).get("entities", [])),
            "events": len(events), "evidence": len(evidence), "edges": len(edges), "hypotheses": len(hyp),
            "recommendations": len(recs), "forecasts": len(forecasts),
            "open_recs": sum(1 for r in recs if r.get("status") in {"proposed", "accepted", "in_progress"}),
            "blocked_recs": sum(1 for r in recs if r.get("status") == "blocked"),
            "overdue_recs": sum(1 for r in recs if (r.get("deadline") or "") < today and r.get("status") in {"proposed", "accepted", "in_progress"}),
            "stale_edges": sum(1 for e in edges if (e.get("review_due") or "") < today and e.get("status") in {"proposed", "plausible", "supported", "contested"}),
            "stale_hyps": sum(1 for h in hyp if (h.get("review_due") or "") < today and h.get("status") in {"open", "contested", "weakening"}),
            "brier": brier, "brier_n": len(resolved),
        },
        "debt": {
            "edges": [{"id": e.get("id"), "missing": missing_edge(e)} for e in edges if missing_edge(e)],
            "hyps": [h.get("id") for h in hyp if not h.get("falsifier") or not h.get("test")],
            "recs": [r.get("id") for r in recs if not r.get("metric") or not r.get("deadline") or r.get("probability") is None],
            "blocked_recs": [{"id": r.get("id"), "action": r.get("action"), "outcome": r.get("outcome")} for r in recs if r.get("status") == "blocked"],
            "overdue_recs": [{"id": r.get("id"), "action": r.get("action"), "deadline": r.get("deadline")} for r in recs if (r.get("deadline") or "") < today and r.get("status") in {"proposed", "accepted", "in_progress"}],
        },
        "open_hyps": [{"id": h.get("id"), "question": h.get("question"), "posterior": h.get("posterior"), "review_due": h.get("review_due")} for h in hyp if h.get("status") in {"open", "contested", "weakening"}],
        "open_recs": [r for r in recs if r.get("status") in {"proposed", "accepted", "in_progress"}],
        "open_forecasts": [f for f in forecasts if f.get("status") == "open"],
    }


# ---------------------------------------------------------------- знания
def scan_claims() -> dict:
    rows = scan_jsonl(CLAIMS)
    topics = Counter(r.get("topic") for r in rows)
    statuses = Counter(r.get("status") for r in rows)
    disputed = [r for r in rows if r.get("status") in ("disputed", "outdated", "superseded")]
    return {
        "ok": True,
        "total": len(rows),
        "ids": [r.get("id") for r in rows],
        "topics": dict(topics.most_common(25)),
        "statuses": dict(statuses),
        "problem": [
            {"id": r.get("id"), "topic": r.get("topic"), "status": r.get("status"), "claim": (r.get("claim") or "")[:140]}
            for r in disputed
        ],
    }


def scan_lightrag() -> dict:
    try:
        with urllib.request.urlopen(LIGHTRAG_URL, timeout=10) as r:
            return {"ok": True, **json.load(r)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ---------------------------------------------------------------- платформы
def scan_platform_memory() -> dict:
    out: dict = {}
    cand = sorted(list((KNOWLEDGE / "imports" / "chatgpt").glob("*-chatgpt.json"))
                  + list((KNOWLEDGE / "imports" / "chatgpt").glob("*-sync.json")))
    p = cand[-1] if cand else None
    if p and p.exists():
        d = json.loads(p.read_text("utf-8"))
        mems = d.get("memories") or []
        out["chatgpt"] = {
            "count": len(mems),
            "memories": [
                {"id": m.get("id"), "text": (m.get("content") or "")[:400]} for m in mems
            ],
            "conversations": (d.get("conversations") or {}).get("total")
            if isinstance(d.get("conversations"), dict)
            else None,
        }
    for plat in ("claude", "kimi", "qwen", "zai"):
        files = sorted((KNOWLEDGE / "imports" / plat).glob("*memory*.json"))
        if not files:
            continue
        txt = ""
        try:
            dd = json.loads(files[0].read_text("utf-8"))
            txt = dd.get("text") or ""
        except Exception:
            pass
        out[plat] = {"count": 1, "chars": len(txt), "tail": txt[-600:]}
    return out


def scan_ds_export() -> dict:
    items = []
    dirs = sorted(DS_EXPORT.parent.glob("md-*"))
    export_dir = dirs[-1] if dirs else DS_EXPORT
    if not export_dir.exists() and _EXPORT_FALLBACK.exists():
        fb = sorted(_EXPORT_FALLBACK.glob("deepseek-export-*"))
        if fb:
            export_dir = fb[-1]
    if export_dir.exists():
        for f in sorted(export_dir.glob("*.md")):
            head = f.read_text("utf-8", "replace")[:1500]
            title = "—"
            created = updated = msgs = "—"
            m = re.search(r"^# (.+)$", head, re.M)
            if m:
                title = m.group(1).strip()
            m = re.search(r"создано: (\S+)", head)
            if m:
                created = m.group(1)[:16]
            m = re.search(r"обновлено: (\S+)", head)
            if m:
                updated = m.group(1)[:16]
            m = re.search(r"сообщений: (\d+)", head)
            if m:
                msgs = int(m.group(1))
            items.append({"file": f.name, "title": title, "created": created, "updated": updated, "messages": msgs})
    return {"ok": True, "count": len(items), "items": items}


def scan_research() -> dict:
    items = []
    if RESEARCH.exists():
        for d in sorted(RESEARCH.iterdir()):
            if not d.is_dir():
                continue
            rep = d / "REPORT.md"
            items.append(
                {
                    "dir": d.name,
                    "has_report": rep.exists(),
                    "report_kb": round(rep.stat().st_size / 1024) if rep.exists() else 0,
                    "mtime": time.strftime("%Y-%m-%d", time.localtime(d.stat().st_mtime)),
                }
            )
    return {"ok": True, "count": len(items), "items": items}


def scan_skills() -> dict:
    names = sorted(p.name for p in SKILLS.iterdir() if p.is_dir()) if SKILLS.exists() else []
    return {"ok": True, "count": len(names), "names": names}


def scan_entries() -> dict:
    """Записи дневника владельца: один файл на день."""
    d = ROOT / "entries"
    items = []
    if d.exists():
        for f in sorted(d.glob("*.md")):
            if f.name.lower() == "readme.md":
                continue
            txt = f.read_text("utf-8", "replace")
            items.append(
                {
                    "file": f.name,
                    "chars": len(txt),
                    "excerpt": " ".join(txt.split())[:300],
                }
            )
    return {"ok": True, "count": len(items), "items": items}


def scan_signals() -> dict:
    """Сигналы: что зависло, что просрочено, что дублируется. Основа раздела «ошибки»."""
    import datetime as _dt
    import re as _re

    board = scan_jsonl(SYSTEM_DIR / "board.jsonl")
    dec = scan_jsonl(SYSTEM_DIR / "decisions.jsonl")
    claims = scan_jsonl(CLAIMS)
    today = _dt.date.today()
    signals: list[dict] = []

    def age_days(ts: str | None) -> int | None:
        ms = _iso_ms(ts)
        if not ms:
            return None
        return int((time.time() * 1000 - ms) / 86400000)

    for t in board:
        st = t.get("status")
        if st not in ("doing", "todo", "blocked"):
            continue
        a = age_days(t.get("updated") or t.get("created"))
        if a is None:
            continue
        if st == "doing" and a > 3:
            signals.append({"kind": "задача стоит", "what": f"{t.get('id')}: {(t.get('title') or '')[:90]}", "age": a})
        elif st == "todo" and a > 7:
            signals.append({"kind": "очередь не движется", "what": f"{t.get('id')}: {(t.get('title') or '')[:90]}", "age": a})

    # используем ту же очищенную очередь, что и раздел «Долги» (closed-by-similarity уже исключены)
    for p in scan_debts().get("pending", []):
        a = age_days(p.get("ts"))
        if a is not None and a > 2:
            signals.append({"kind": "решение ждёт человека", "what": p["q"][:110], "age": a})

    for c in claims:
        if c.get("status") not in ("disputed", "outdated"):
            continue
        a = age_days(c.get("ts"))
        if a is not None and a > 7:
            signals.append({"kind": "спор висит", "what": f"{c.get('id')}: {(c.get('claim') or '')[:90]}", "age": a})

    # фронты, которые замолчали
    try:
        for f in (scan_ctxdb().get("fronts") or []):
            ds = f.get("days_silent")
            if ds is not None and ds >= 7 and f.get("chunks", 0) >= 100:
                if f.get("completed"):
                    # завершённый фронт — не сигнал; фиксируется в разделе 14
                    continue
                tail = (f.get("last_assistant") or "")[:120]
                signals.append(
                    {
                        "kind": "фронт молчит",
                        "what": f"{f['project']}: {f['chunks']} фрагментов, {ds} дн. тишины, признаков завершения нет. Последнее: {tail}",
                        "age": ds,
                    }
                )
    except Exception:
        pass

    # дисциплина ведения проекта: записи и паспорт ECONA
    ent_dir = ROOT / "entries"
    ent_files = sorted(ent_dir.glob("20??-??-??.md")) if ent_dir.exists() else []
    if not ent_files:
        signals.append({"kind": "нет записей дневника", "what": "entries/ пуст — личный слой не ведётся", "age": None})
    else:
        last = ent_files[-1].stem
        try:
            d = _dt.date.fromisoformat(last)
            gap = (today - d).days
            if gap > 3:
                signals.append({"kind": "записи заброшены", "what": f"последняя запись {last}, {gap} дн. назад", "age": gap})
        except Exception:
            pass

    econa_status = ROOT / "analysis" / "econa-status.md"
    if econa_status.exists():
        gap = int((time.time() - econa_status.stat().st_mtime) / 86400)
        if gap > 7:
            signals.append({"kind": "паспорт ECONA не обновлялся", "what": f"{gap} дн. с последнего обновления", "age": gap})

    for dl in scan_debts().get("deadlines", []):
        left = dl.get("days_left")
        if left is not None and left < 0:
            signals.append({"kind": "срок прошёл", "what": f"{dl['date']}: {dl['what'][:90]}", "age": -left})

    # дубли в истории доски
    seen: list[tuple[str, str]] = []
    for t in board:
        title = (t.get("title") or "").lower()
        words = set(_re.findall(r"[а-яёa-z0-9]{4,}", title))
        for prev_id, prev_title, prev_words in seen:
            inter = words & prev_words
            union = words | prev_words
            if union and len(inter) / len(union) >= 0.5:
                signals.append(
                    {"kind": "дубль задач", "what": f"{prev_id} ≈ {t.get('id')}: {prev_title[:60]}", "age": 0}
                )
        seen.append((t.get("id") or "?", title, words))

    return {"ok": True, "count": len(signals), "items": signals[:20]}


def scan_expectations() -> dict:
    """Сверка «ожидал / вышло» из записей дневника."""
    d = ROOT / "entries"
    rows = []
    if d.exists():
        for f in sorted(d.glob("20??-??-??.md")):
            date = f.stem
            for line in f.read_text("utf-8", "replace").splitlines():
                stripped = line.strip()
                if not stripped.startswith(("-", "*")):
                    continue
                low = stripped.lower()
                if "ждал" not in low and "ожида" not in low:
                    continue
                clean = stripped.lstrip("-* ").strip()
                parts = re.split(r"\s*(?:→|->|=>|вышло:)\s*", clean, maxsplit=1, flags=re.I)
                want = re.sub(r"^(ждал[аи]?|ожидал[аи]?|ожидание)\s*:\s*", "", parts[0], flags=re.I).strip()
                want = re.sub(r"[\s—–-]+$", "", want)
                if not want:
                    continue
                got = parts[1].strip() if len(parts) > 1 else ""
                rows.append(
                    {
                        "date": date,
                        "want": want[:200],
                        "got": got[:200],
                        "status": "сверено" if got else "не сверено",
                    }
                )
    return {"ok": True, "count": len(rows), "items": rows[:50]}


def check_sources() -> list[tuple[str, bool, str]]:
    """Проверка источников перед недельным прогоном."""
    checks = [
        ("ctxdb", CTXDB.exists(), str(CTXDB)),
        ("сессии", SESSIONS_ROOT.exists(), str(SESSIONS_ROOT)),
        ("реестр пространств", WORKSPACE_JSON.exists(), str(WORKSPACE_JSON)),
        ("доска", (SYSTEM_DIR / "board.jsonl").exists(), str(SYSTEM_DIR / "board.jsonl")),
        ("решения", (SYSTEM_DIR / "decisions.jsonl").exists(), str(SYSTEM_DIR / "decisions.jsonl")),
        ("база знаний", CLAIMS.exists(), str(CLAIMS)),
        ("открытые пункты почты", OPEN_ITEMS.exists(), str(OPEN_ITEMS)),
        ("каталог записей", (ROOT / "entries").exists(), str(ROOT / "entries")),
        ("паспорт ECONA", (ROOT / "analysis" / "econa-status.md").exists(), "analysis/econa-status.md"),
        ("причинная тетрадь", (CAUSAL / "edges.jsonl").exists(), "analysis/causal/edges.jsonl"),
    ]
    exports = sorted(EXPORT_ROOT.glob("md-*"))
    if not exports and _EXPORT_FALLBACK.exists():
        exports = sorted(_EXPORT_FALLBACK.glob("deepseek-export-*"))
    checks.append(("экспорт DeepSeek", bool(exports), str(exports[-1]) if exports else "нет каталогов md-*"))
    imports = sorted(list((KNOWLEDGE / "imports" / "chatgpt").glob("*-chatgpt.json"))
                     + list((KNOWLEDGE / "imports" / "chatgpt").glob("*-sync.json")))
    checks.append(("импорт ChatGPT", bool(imports), str(imports[-1]) if imports else "нет файлов *-chatgpt.json"))
    return checks


# самый свежий файл открытых пунктов из почтового рабочего пространства (любой ящик);
# можно переопределить переменной окружения DIARY_OPEN_ITEMS
_oic = sorted(Path("/root/deepseek_harness/e-mail/mailboxes").glob("*/out/OPEN-ITEMS.md"),
              key=lambda x: x.stat().st_mtime, reverse=True)
OPEN_ITEMS = Path(os.environ["DIARY_OPEN_ITEMS"]) if os.environ.get("DIARY_OPEN_ITEMS") else (
    _oic[0] if _oic else Path("/nonexistent/OPEN-ITEMS.md"))

# вопросы, которые не являются реальными решениями (тесты, служебные проверки)
_TEST_MARKERS = ("тестов", "куда отправить задачу", "куда направить задачу", "grafana", "проверка связи", "проверить арбитра")


def _iso_ms(ts: str | None) -> float:
    from datetime import datetime

    if not ts:
        return 0.0
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000
    except Exception:
        return 0.0


def scan_debts() -> dict:
    """Долги: что висит в работе, что ждёт человека, что спорно, какие сроки горят."""
    board = scan_jsonl(SYSTEM_DIR / "board.jsonl")
    dec = scan_jsonl(SYSTEM_DIR / "decisions.jsonl")
    claims = scan_jsonl(CLAIMS)
    now = time.time() * 1000

    tasks = []
    for t in board:
        if t.get("status") not in ("doing", "todo", "blocked"):
            continue
        upd = _iso_ms(t.get("updated") or t.get("created"))
        tasks.append(
            {
                "id": t.get("id"),
                "status": t.get("status"),
                "title": (t.get("title") or "")[:120],
                "age_days": int((now - upd) / 86400000) if upd else None,
            }
        )

    # один вопрос — одно решение: берём последнюю запись по нормализованному тексту
    def _norm_q(q: str) -> str:
        return re.sub(r"[^а-яa-z0-9]+", " ", (q or "").lower()).strip()

    last_by_q: dict[str, dict] = {}
    for d in dec:
        last_by_q[_norm_q(d.get("question"))] = d

    # вопрос решён позже, если есть более поздняя запись с похожим текстом и ответом
    import difflib

    def _sim(a: str, b: str) -> float:
        return difflib.SequenceMatcher(None, a, b).ratio()

    answered = [d for d in dec if str(d.get("answer")) not in ("needs_human", "")]

    pending = []
    for d in last_by_q.values():
        q = d.get("question") or ""
        if str(d.get("answer")) != "needs_human":
            continue
        if any(m in q.lower() for m in _TEST_MARKERS):
            continue
        nq = _norm_q(q)
        resolved_by = None
        for a in answered:
            if (a.get("ts") or "") <= (d.get("ts") or ""):
                continue
            if _sim(nq, _norm_q(a.get("question") or "")) >= 0.55:
                resolved_by = a
                break
        if resolved_by is not None:
            continue  # закрыт более поздним решением — в очередь не попадает
        pending.append({"id": d.get("id"), "q": q[:140], "ts": iso_to_dt(d.get("ts"))})

    disputes = [
        {"id": c.get("id"), "topic": c.get("topic"), "status": c.get("status"), "claim": (c.get("claim") or "")[:120]}
        for c in claims
        if c.get("status") in ("disputed", "outdated")
    ]

    deadlines = []
    seen = set()
    today = time.localtime()[:3]
    date_re = r"(\d{2})\.(\d{2})(?:\.(\d{4}))?(?:\s+в\s+(\d{2}:\d{2}))?"
    headers = {"что", "дата", "объект", "пункт", "вопрос", "срок"}
    if OPEN_ITEMS.exists():
        for line in OPEN_ITEMS.read_text("utf-8", "replace").splitlines():
            if not line.startswith("|") or "---" in line:
                continue
            cells = [re.sub(r"[*_`]", "", c).strip() for c in line.strip("|").split("|")]
            if len(cells) < 2 or cells[0].lower().rstrip(":") in headers:
                continue
            when = what = None
            if re.fullmatch(r"\d{2}\.\d{2}(?:\.\d{4})?", cells[0]):
                when = cells[0]
                what = cells[2] if len(cells) >= 3 and cells[2] else cells[1]
            else:
                # срок в тексте строки: «… закрывается 09.12 в 17:06», «Срок … 13.11»
                for cell in cells[1:]:
                    low = cell.lower()
                    if "закрыва" not in low and "срок" not in low:
                        continue
                    hits = [m.group(0) for m in re.finditer(date_re, cell)]
                    if hits:
                        when = hits[-1]
                        what = cells[0]
                        break
            if not when or not what:
                continue
            what = what[:120]
            m = re.match(date_re, when)
            dd, mm, yy, tt = m.groups()
            year = int(yy) if yy else today[0]
            days = None
            try:
                import datetime as _dt

                d = _dt.date(year, int(mm), int(dd))
                if not yy and (d - _dt.date(*today)).days < -60:
                    d = _dt.date(year + 1, int(mm), int(dd))
                days = (d - _dt.date(*today)).days
            except Exception:
                pass
            key = (when, what)
            if key in seen:
                continue
            seen.add(key)
            deadlines.append({"date": when, "what": what, "days_left": days, "hot": days is not None and 0 <= days <= 7})
    return {"ok": True, "tasks": tasks, "pending": pending, "disputes": disputes, "deadlines": deadlines[:12]}


# ---------------------------------------------------------------- изменения
def diff_snapshots(prev: dict | None, cur: dict) -> dict:
    """Что изменилось с прошлого скана: задачи, решения, знания, объёмы, отчёты, записи."""
    out: dict = {
        "prev_at": (prev or {}).get("generated_at"),
        "first_run": prev is None,
        "tasks_new": [],
        "tasks_status": [],
        "decisions_new": [],
        "claims_new": 0,
        "chunks": [],
        "sessions_new": None,
        "research_new": [],
        "entries_new": [],
    }
    if not prev:
        return out

    def by_id(block: str, key: str = "id") -> dict:
        items = ((cur.get("contour") or {}).get(block) or {}).get("tasks") or []
        return {i.get(key): i for i in items}

    pt = {(t or {}).get("id"): t for t in ((prev.get("contour") or {}).get("board") or {}).get("tasks") or []}
    ct = {(t or {}).get("id"): t for t in ((cur.get("contour") or {}).get("board") or {}).get("tasks") or []}
    for i, t in ct.items():
        if i not in pt:
            out["tasks_new"].append(f"{i} — {(t.get('title') or '')[:80]}")
        elif t.get("status") != pt[i].get("status"):
            out["tasks_status"].append(f"{i}: {pt[i].get('status')} → {t.get('status')}")

    pd = {d.get("id") for d in ((prev.get("contour") or {}).get("decisions") or {}).get("questions") or []}
    for d in ((cur.get("contour") or {}).get("decisions") or {}).get("questions") or []:
        if d.get("id") not in pd:
            out["decisions_new"].append(f"{d.get('id')}: {(d.get('q') or '')[:80]} → {d.get('answer')}")

    prev_claims = prev.get("claims") or {}
    cids = set((cur.get("claims") or {}).get("ids") or [])
    out["claims_new"] = None if "ids" not in prev_claims else len(cids - set(prev_claims.get("ids") or []))

    pp = {x.get("project"): x.get("chunks") for x in (prev.get("ctxdb") or {}).get("projects") or []}
    for x in (cur.get("ctxdb") or {}).get("projects") or []:
        delta = x.get("chunks", 0) - (pp.get(x.get("project")) or 0)
        if delta:
            out["chunks"].append(f"{x.get('project')}: +{delta}")

    ps = len((prev.get("sessions") or {}).get("sessions") or [])
    cs = len((cur.get("sessions") or {}).get("sessions") or [])
    out["sessions_new"] = cs - ps

    pres = {r.get("dir") for r in (prev.get("research") or {}).get("items") or []}
    out["research_new"] = [
        f"{r.get('dir')} ({r.get('mtime')})" for r in (cur.get("research") or {}).get("items") or [] if r.get("dir") not in pres
    ]

    pent = {e.get("file") for e in (prev.get("entries") or {}).get("items") or []}
    out["entries_new"] = [
        e.get("file") for e in (cur.get("entries") or {}).get("items") or [] if e.get("file") not in pent
    ]
    return out


def week_numbers(ctxdb: dict, sessions: dict, contour: dict) -> dict:
    """Неделя в цифрах: последние 7 дней по всем источникам."""
    import datetime as _dt

    today = _dt.date.today()
    cutoff = (today - _dt.timedelta(days=6)).isoformat()
    days = [d for d in (ctxdb.get("days") or []) if d.get("date", "") >= cutoff]
    tasks_done = [
        t
        for t in ((contour.get("board") or {}).get("tasks") or [])
        if t.get("status") == "done" and (t.get("updated") or "")[:10] >= cutoff
    ]
    dec = [
        d
        for d in ((contour.get("decisions") or {}).get("questions") or [])
        if (d.get("ts") or "")[:10] >= cutoff
    ]
    sess = [s for s in (sessions.get("sessions") or []) if (s.get("created") or "")[:10] >= cutoff]
    return {
        "since": cutoff,
        "chunks": sum(d.get("chunks", 0) for d in days),
        "days_active": len([d for d in days if d.get("chunks", 0) > 0]),
        "sessions": len(sess),
        "tasks_done": len(tasks_done),
        "decisions": len(dec),
        "claims": (ctxdb.get("chunks_total") or 0) and None,
    }


# ---------------------------------------------------------------- отчёт
def render_md(data: dict) -> str:
    L: list[str] = []
    L.append(f"# Сканирование памяти · {time.strftime('%Y-%m-%d %H:%M')}")
    L.append("")
    L.append(f"Хост: `{data.get('host')}` · проект: `{ROOT}`")
    L.append("")

    ch = data.get("changes") or {}
    L.append("## 0. Изменения с прошлого скана")
    L.append("")
    if ch.get("first_run"):
        L.append("Первый скан — сравнивать не с чем.")
    else:
        L.append(f"Прошлый скан: {ch.get('prev_at')}")
        L.append("")
        if ch.get("tasks_status"):
            L.append("Задачи сменили статус: " + "; ".join(ch["tasks_status"]))
        if ch.get("tasks_new"):
            L.append("Новые задачи: " + "; ".join(ch["tasks_new"]))
        if ch.get("decisions_new"):
            L.append("Новые решения: " + "; ".join(ch["decisions_new"]))
        if ch.get("claims_new"):
            L.append(f"Новых утверждений в базе знаний: {ch['claims_new']}")
        if ch.get("chunks"):
            L.append("Прирост фрагментов: " + ", ".join(ch["chunks"]))
        if ch.get("sessions_new") is not None:
            L.append(f"Новых сессий: {ch['sessions_new']}")
        if ch.get("research_new"):
            L.append("Новые отчёты: " + ", ".join(ch["research_new"]))
        if ch.get("entries_new"):
            L.append("Новые записи: " + ", ".join(ch["entries_new"]))
    L.append("")

    c = data.get("ctxdb", {})
    L.append("## 1. История чатов DSH (ctxdb)")
    L.append("")
    L.append(f"Всего фрагментов: **{c.get('chunks_total')}**")
    L.append("")
    L.append("| Проект | Фрагментов | Первый | Последний |")
    L.append("|---|---:|---|---|")
    for p in (c.get("projects") or [])[:14]:
        L.append(f"| {p['project']} | {p['chunks']} | {p['first']} | {p['last']} |")
    L.append("")
    L.append("Виды: " + ", ".join(f"{k} — {v}" for k, v in (c.get("kinds") or {}).items()))
    L.append("")
    days = c.get("days") or []
    if days:
        L.append("Активность по дням (последние 14): " + ", ".join(f"{d['date'][5:]}={d['chunks']}" for d in days[:14]))
        L.append("")
    terms = c.get("terms") or []
    if terms:
        L.append("Частые термины памяти: " + ", ".join(f"{t['term']} ({t['count']})" for t in terms[:25]))
        L.append("")
    lr_proj = c.get("last_requests") or {}
    if lr_proj:
        L.append("Последние запросы по фронтам:")
        L.append("")
        L.append("| Проект | Что делалось (последние запросы) |")
        L.append("|---|---|")
        for proj, reqs in lr_proj.items():
            joined = " · ".join(r[:110] for r in reqs)
            L.append(f"| {proj} | {joined} |")
        L.append("")

    s = data.get("sessions", {})
    L.append("## 2. Сессии DSH по рабочим пространствам")
    L.append("")
    L.append("| Пространство | Сессий | Ходов | Токенов (out) | Последняя |")
    L.append("|---|---:|---:|---:|---|")
    for name, w in (s.get("by_workspace") or {}).items():
        L.append(f"| {name} | {w['sessions']} | {w['user_turns']} | {w['tokens']} | {w['last']} |")
    L.append("")
    L.append("Последние сессии с первыми запросами:")
    L.append("")
    for it in (s.get("sessions") or [])[:12]:
        L.append(f"- **{it['last']}** · `{it['workspace']}` · ходов {it['user_turns']} · {it.get('cwd') or ''}")
        for p in (it.get("prompts") or [])[:2]:
            L.append(f"  - {p['ts']}: {p['text'][:220]}")
    L.append("")

    k = data.get("contour", {})
    L.append("## 3. Операционный контур")
    L.append("")
    b = k.get("board", {})
    L.append(f"Доска: **{b.get('total')}** задач · " + ", ".join(f"{s_} — {n}" for s_, n in (b.get("by_status") or {}).items()))
    L.append("")
    for t in (b.get("tasks") or [])[-10:]:
        L.append(f"- `{t['id']}` [{t['status']}] {t['title']}")
    d = k.get("decisions", {})
    L.append("")
    L.append(f"Решения: **{d.get('total')}**")
    for q in (d.get("questions") or [])[-8:]:
        L.append(f"- {q['ts']} · {q['q'][:120]} → {q['mode']}: {q['answer'][:80]}")
    a = k.get("artefacts", {})
    L.append("")
    L.append(f"Артефакты: **{a.get('total')}** · " + ", ".join(f"{s_} — {n}" for s_, n in (a.get("kinds") or {}).items()))
    L.append("")

    cl = data.get("claims", {})
    L.append("## 4. База знаний")
    L.append("")
    L.append(f"Утверждений: **{cl.get('total')}** · " + ", ".join(f"{s_} — {n}" for s_, n in (cl.get("statuses") or {}).items()))
    L.append("")
    L.append("Темы: " + ", ".join(f"{t} — {n}" for t, n in (cl.get("topics") or {}).items()))
    if cl.get("problem"):
        L.append("")
        L.append("Требуют внимания:")
        for r in cl["problem"][:10]:
            L.append(f"- `{r['id']}` [{r['status']}] {r['topic']}: {r['claim'][:100]}")
    L.append("")

    lr = data.get("lightrag", {})
    L.append("## 5. Граф памяти LightRAG")
    L.append("")
    if lr.get("ok"):
        keys = ("graph_nodes", "graph_edges", "documents", "inserted", "entities")
        L.append(", ".join(f"{k_}={lr[k_]}" for k_ in keys if k_ in lr) or json.dumps(lr, ensure_ascii=False)[:300])
    else:
        L.append(f"недоступен: {lr.get('error')}")
    L.append("")

    pm = data.get("platform_memory", {})
    L.append("## 6. Память платформ")
    L.append("")
    cg = pm.get("chatgpt") or {}
    L.append(f"ChatGPT: **{cg.get('count')}** записей памяти · чатов в экспорте: {cg.get('conversations')}")
    for m in (cg.get("memories") or []):
        L.append(f"- {m['text'][:200]}")
    L.append("")
    for plat in ("claude", "kimi", "qwen", "zai"):
        if plat in pm:
            L.append(f"{plat}: {pm[plat].get('chars')} символов")
    L.append("")

    ds = data.get("ds_export", {})
    L.append("## 7. Экспорт истории DeepSeek")
    L.append("")
    L.append(f"Чатов: **{ds.get('count')}**")
    for it in (ds.get("items") or []):
        L.append(f"- {it['created'][:10]} · {it['title'][:90]} · сообщений {it['messages']}")
    L.append("")

    r = data.get("research", {})
    L.append("## 8. Исследовательские отчёты")
    L.append("")
    L.append(", ".join(f"{it['dir']} ({it['mtime']})" for it in (r.get("items") or [])))
    L.append("")

    sk = data.get("skills", {})
    L.append("## 9. Навыки autoharness")
    L.append("")
    L.append(f"Всего: {sk.get('count')}")
    L.append(", ".join(sk.get("names") or []))
    L.append("")

    dbt = data.get("debts", {})
    L.append("## 10. Долги недели")
    L.append("")
    L.append("**В работе и в очереди:**")
    L.append("")
    for t in (dbt.get("tasks") or []):
        age = f", {t['age_days']} дн." if t.get("age_days") is not None else ""
        L.append(f"- `{t['id']}` [{t['status']}{age}] {t['title']}")
    L.append("")
    L.append("**Ждут человека (без тестовых):**")
    L.append("")
    for p in (dbt.get("pending") or []):
        L.append(f"- {p['ts']} · {p['q']}")
    L.append("")
    L.append("**Спорное и устаревшее в базе знаний:**")
    L.append("")
    for s in (dbt.get("disputes") or []):
        L.append(f"- `{s['id']}` [{s['status']}] {s['topic']}: {s['claim']}")
    L.append("")
    if dbt.get("deadlines"):
        L.append("**Сроки из открытых пунктов (почта):**")
        L.append("")
        for d in dbt["deadlines"]:
            mark = "🔥 " if d.get("hot") else ""
            left = d.get("days_left")
            tail = f" · {left} дн." if left is not None else ""
            L.append(f"- {mark}{d['date']} · {d['what']}{tail}")
        L.append("")

    en = data.get("entries", {})
    L.append("## 11. Записи владельца")
    L.append("")
    L.append(f"Файлов: **{en.get('count')}**")
    for it in (en.get("items") or []):
        L.append(f"- {it['file']} ({it['chars']} симв.): {it['excerpt'][:240]}")
    L.append("")

    sg = data.get("signals", {})
    L.append("## 12. Сигналы")
    L.append("")
    L.append(f"Всего: **{sg.get('count')}**")
    for it in (sg.get("items") or []):
        age = f" · {it['age']} дн." if it.get("age") else ""
        L.append(f"- [{it['kind']}{age}] {it['what']}")
    L.append("")

    ex = data.get("expectations", {})
    L.append("## 13. Ожидания и факты")
    L.append("")
    L.append(f"Записей со сверкой: **{ex.get('count')}**")
    for it in (ex.get("items") or []):
        mark = "✔" if it["status"] == "сверено" else "…"
        L.append(f"- {mark} {it['date']}: {it['want']}" + (f" → {it['got']}" if it.get("got") else ""))
    L.append("")

    fr = (data.get("ctxdb") or {}).get("fronts") or []
    if fr:
        L.append("## 14. Фронты: активность и молчание")
        L.append("")
        L.append("| Проект | Фрагментов | Последний | Молчит, дн. | Итог |")
        L.append("|---|---:|---|---:|---|")
        for f in sorted(fr, key=lambda x: -(x.get("chunks") or 0))[:14]:
            if (f.get("days_silent") or 0) < 7:
                verdict = "активен"
            elif f.get("completed"):
                verdict = "завершён"
            elif (f.get("chunks") or 0) >= 100:
                verdict = "не подтверждён"
            else:
                verdict = "служебный"
            L.append(f"| {f['project']} | {f['chunks']} | {f['last']} | {f.get('days_silent')} | {verdict} |")
        L.append("")
    wk = data.get("week") or {}
    if wk:
        L.append("## 15. Неделя в цифрах")
        L.append("")
        L.append(f"Окно: с {wk.get('since')}")
        L.append("")
        L.append("| Показатель | Значение |")
        L.append("|---|---:|")
        L.append(f"| Фрагментов чатов | {wk.get('chunks')} |")
        L.append(f"| Дней с активностью | {wk.get('days_active')} из 7 |")
        L.append(f"| Сессий создано | {wk.get('sessions')} |")
        L.append(f"| Задач закрыто | {wk.get('tasks_done')} |")
        L.append(f"| Решений принято | {wk.get('decisions')} |")
        L.append("")

    ca = data.get("causal") or {}
    L.append("## 16. Причинный контур (Causal Ledger)")
    L.append("")
    if not ca.get("ok"):
        L.append(f"Не прочитан: {ca.get('error', 'нет данных')}")
    else:
        st = ca.get("stats", {})
        L.append(f"Сущностей {st.get('entities')}, событий {st.get('events')}, улик {st.get('evidence')}, "
                 f"рёбер {st.get('edges')}, гипотез {st.get('hypotheses')}, рекомендаций {st.get('recommendations')}, "
                 f"прогнозов {st.get('forecasts')}.")
        L.append("")
        L.append(f"Открытых рекомендаций: {st.get('open_recs')}, заблокированных: {st.get('blocked_recs')}, "
                 f"просроченных: {st.get('overdue_recs')}; просрочено рёбер: {st.get('stale_edges')}, "
                 f"гипотез: {st.get('stale_hyps')}; Brier: {st.get('brier')} (n={st.get('brier_n')}).")
        L.append("")
        debt = ca.get("debt", {})
        if debt.get("edges"):
            L.append("Рёбра с пробелами: " + "; ".join(f"{d['id']} — {', '.join(d['missing'])}" for d in debt["edges"]))
            L.append("")
        if debt.get("blocked_recs"):
            L.append("Заблокировано:")
            for r in debt["blocked_recs"]:
                L.append(f"- `{r['id']}` {r['action']} — {r.get('outcome') or 'ждёт решения'}")
            L.append("")
        if debt.get("overdue_recs"):
            L.append("Просрочено:")
            for r in debt["overdue_recs"]:
                L.append(f"- `{r['id']}` {r['action']} — срок {r['deadline']}")
            L.append("")
        if ca.get("open_forecasts"):
            L.append("Открытые прогнозы:")
            for f in ca["open_forecasts"]:
                L.append(f"- `{f['id']}` {f['question']} — {f.get('probability')} к {f.get('resolve_by')}")
            L.append("")


    return "\n".join(L)


def main() -> int:
    import socket

    if "--check" in sys.argv:
        bad = 0
        print("Проверка источников перед сканом:")
        for name, ok, detail in check_sources():
            print(f"  {'OK  ' if ok else 'FAIL'} {name}: {detail}")
            bad += 0 if ok else 1
        print("итог:", "все источники на месте" if not bad else f"проблем: {bad}")
        return 1 if bad else 0

    data = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "host": socket.gethostname(),
        "ctxdb": scan_ctxdb(),
        "sessions": scan_sessions(),
        "contour": scan_contour(),
        "claims": scan_claims(),
        "lightrag": scan_lightrag(),
        "platform_memory": scan_platform_memory(),
        "ds_export": scan_ds_export(),
        "research": scan_research(),
        "skills": scan_skills(),
        "entries": scan_entries(),
        "expectations": scan_expectations(),
        "debts": scan_debts(),
        "signals": scan_signals(),
        "causal": scan_causal(),
    }
    data["week"] = week_numbers(data["ctxdb"], data["sessions"], data["contour"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d")
    jpath = OUT_DIR / f"{stamp}.json"
    mpath = OUT_DIR / f"{stamp}.md"
    # прошлый снимок: сегодняшний (если перезапуск), иначе самый свежий из прежних дат
    prev_path = jpath if jpath.exists() else None
    if prev_path is None:
        cand = sorted(OUT_DIR.glob("20??-??-??.json"))
        prev_path = cand[-1] if cand else None
    prev = None
    if prev_path is not None:
        try:
            prev = json.loads(prev_path.read_text("utf-8"))
        except Exception:
            prev = None
    data["changes"] = diff_snapshots(prev, data)
    jpath.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    mpath.write_text(render_md(data), "utf-8")
    print(f"ok: {jpath}")
    print(f"ok: {mpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
