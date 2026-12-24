#!/usr/bin/env python3
"""Causal Ledger «Дневника» — события, улики, рёбра, гипотезы, рекомендации, прогнозы.

Минимальный слой причинной аналитики (Causal Ledger v1). Источник правды —
JSONL/JSON в analysis/causal/. Markdown-витрины (weekly-causal.md, graph.json)
пересобираются командой rebuild.

Команды: init, add-event, add-evidence, add-edge, add-hypothesis,
add-recommendation, add-forecast, close-rec, resolve-forecast,
update-edge, update-hypothesis, validate, stats, rebuild, weekly.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "analysis" / "causal"

FILES = {
    "entities": "entities.json",
    "events": "events.jsonl",
    "evidence": "evidence.jsonl",
    "edges": "edges.jsonl",
    "hypotheses": "hypotheses.json",
    "recommendations": "recommendations.jsonl",
    "forecasts": "forecasts.jsonl",
}

EDGE_TYPES = {"CAUSES", "PREVENTS", "ENABLES", "CORRELATES", "EXPLAINS", "SUPPORTS", "CONTRADICTS", "PREDICTS"}
EDGE_STATUS = {"proposed", "plausible", "supported", "contested", "refuted", "retired"}
HYP_STATUS = {"open", "supported", "refuted", "contested", "weakening", "superseded"}
REC_STATUS = {"proposed", "accepted", "in_progress", "done", "partial", "not_done", "blocked", "dropped", "transferred"}
FORECAST_STATUS = {"open", "resolved", "void"}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def today() -> str:
    return date.today().isoformat()


def read_jsonl(name: str) -> list[dict[str, Any]]:
    p = DATA / FILES[name]
    if not p.exists():
        return []
    rows: list[dict[str, Any]] = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise SystemExit(f"{p}:{i}: битый JSON: {e}")
    return rows


def write_jsonl(name: str, rows: list[dict[str, Any]]) -> None:
    p = DATA / FILES[name]
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(p)


def append_jsonl(name: str, row: dict[str, Any]) -> None:
    p = DATA / FILES[name]
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_json(name: str) -> dict[str, Any]:
    p = DATA / FILES[name]
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(name: str, data: dict[str, Any]) -> None:
    p = DATA / FILES[name]
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def next_id(prefix: str, rows: list[dict[str, Any]]) -> str:
    nums: list[int] = []
    for r in rows:
        v = str(r.get("id", ""))
        if v.startswith(prefix):
            try:
                nums.append(int(v[len(prefix):]))
            except ValueError:
                pass
    return f"{prefix}{max(nums, default=0) + 1:04d}"


def entities_all() -> list[dict[str, Any]]:
    return read_json("entities").get("entities", [])


def entity_ids() -> set[str]:
    return {e["id"] for e in entities_all()}


def split_csv(s: str | None) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def check_date(v: str | None, field: str, errors: list[str]) -> None:
    if not v:
        errors.append(f"{field}: нет даты")
        return
    try:
        date.fromisoformat(v)
    except ValueError:
        errors.append(f"{field}: дата не YYYY-MM-DD: {v}")


def cmd_init(args: argparse.Namespace) -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    if not (DATA / FILES["entities"]).exists():
        write_json("entities", {"version": 1, "updated_at": today(), "entities": []})
    for name in ("events", "evidence", "edges", "recommendations", "forecasts"):
        p = DATA / FILES[name]
        if not p.exists():
            p.write_text("", encoding="utf-8")
    if not (DATA / FILES["hypotheses"]).exists():
        write_json("hypotheses", {"version": 1, "updated_at": today(), "hypotheses": []})
    print(f"init: {DATA}")
    return 0


def cmd_add_event(args: argparse.Namespace) -> int:
    rows = read_jsonl("events")
    row = {
        "id": next_id("EV-", rows),
        "date": args.date or today(),
        "type": args.type,
        "title": args.title,
        "detail": args.detail or "",
        "entities": split_csv(args.entities),
        "source": args.source,
        "importance": args.importance,
        "created_at": now(),
    }
    append_jsonl("events", row)
    print(row["id"])
    return 0


def cmd_add_evidence(args: argparse.Namespace) -> int:
    rows = read_jsonl("evidence")
    row = {
        "id": next_id("EVID-", rows),
        "date": args.date or today(),
        "ref": args.ref,
        "claim": args.claim,
        "event_ids": split_csv(args.event_id),
        "reliability": args.reliability,
        "directness": args.directness,
        "independence_group": args.independence_group or args.ref,
        "diagnosticity": split_csv(args.diagnosticity),
        "extracted_by": args.extracted_by,
        "note": args.note or "",
        "created_at": now(),
    }
    append_jsonl("evidence", row)
    print(row["id"])
    return 0


def cmd_add_edge(args: argparse.Namespace) -> int:
    rows = read_jsonl("edges")
    row = {
        "id": next_id("E-", rows),
        "type": args.type,
        "cause": args.cause,
        "effect": args.effect,
        "polarity": args.polarity,
        "lag_days": args.lag_days,
        "mechanism": args.mechanism,
        "status": args.status,
        "confidence": args.confidence,
        "evidence_ids": split_csv(args.evidence),
        "counterevidence_ids": split_csv(args.counterevidence),
        "alternatives": split_csv(args.alternatives),
        "confounders": split_csv(args.confounders),
        "falsifier": args.falsifier,
        "domain": args.domain,
        "source": args.source,
        "created_at": today(),
        "review_due": args.review_due,
        "extracted_by": args.extracted_by,
    }
    append_jsonl("edges", row)
    print(row["id"])
    return 0


def cmd_add_hypothesis(args: argparse.Namespace) -> int:
    data = read_json("hypotheses")
    hyps = data.setdefault("hypotheses", [])
    if args.id:
        hid = args.id
    else:
        nums = [int(h["id"].split("-")[1]) for h in hyps if str(h.get("id", "")).startswith("H-") and h["id"].split("-")[1].isdigit()]
        hid = f"H-{max(nums, default=0) + 1:02d}"
    row = {
        "id": hid,
        "question": args.question,
        "statement": args.statement,
        "domain": args.domain,
        "status": args.status,
        "posterior": args.posterior,
        "alternatives": split_csv(args.alternatives),
        "evidence_ids": split_csv(args.evidence),
        "falsifier": args.falsifier,
        "test": args.test,
        "created_at": args.created_at or today(),
        "last_reviewed": args.last_reviewed or today(),
        "review_due": args.review_due,
        "source": args.source,
    }
    hyps.append(row)
    data["updated_at"] = today()
    write_json("hypotheses", data)
    print(hid)
    return 0


def cmd_add_recommendation(args: argparse.Namespace) -> int:
    rows = read_jsonl("recommendations")
    row = {
        "id": next_id("REC-", rows),
        "date": args.date or today(),
        "action": args.action,
        "domain": args.domain,
        "claim_id": args.claim_id or "",
        "expected_effect": args.expected_effect or "",
        "metric": args.metric,
        "baseline": args.baseline or "",
        "target": args.target,
        "probability": args.probability,
        "effort": args.effort,
        "deadline": args.deadline,
        "status": args.status,
        "priority": args.priority,
        "source": args.source,
        "external_ref": args.external_ref or "",
        "outcome": args.outcome or "",
        "realized_effect": "",
        "repeat_count": args.repeat_count,
        "created_at": now(),
        "history": [],
    }
    append_jsonl("recommendations", row)
    print(row["id"])
    return 0


def cmd_add_forecast(args: argparse.Namespace) -> int:
    rows = read_jsonl("forecasts")
    row = {
        "id": next_id("F-", rows),
        "date": args.date or today(),
        "question": args.question,
        "probability": args.probability,
        "resolve_by": args.resolve_by,
        "domain": args.domain,
        "status": "open",
        "outcome": "",
        "brier": None,
        "source": args.source,
        "created_at": now(),
    }
    append_jsonl("forecasts", row)
    print(row["id"])
    return 0


def _mutate_jsonl(name: str, key: str, value: str, fn) -> dict[str, Any] | None:
    rows = read_jsonl(name)
    found = None
    for r in rows:
        if r.get(key) == value:
            fn(r)
            found = r
            break
    if found is None:
        return None
    write_jsonl(name, rows)
    return found


def cmd_close_rec(args: argparse.Namespace) -> int:
    if args.status in {"done", "not_done", "partial", "blocked", "dropped", "transferred"} and not (args.outcome or args.evidence_id):
        print("для терминального статуса нужен --outcome или --evidence-id", file=sys.stderr)
        return 2
    def fn(r: dict[str, Any]) -> None:
        r.setdefault("history", []).append({"ts": now(), "event": f"status -> {args.status}", "outcome": args.outcome or "", "by": args.by})
        r["status"] = args.status
        r["outcome"] = args.outcome or r.get("outcome", "")
        if args.realized_effect is not None:
            r["realized_effect"] = args.realized_effect
        if args.evidence_id:
            r.setdefault("evidence_ids", []).append(args.evidence_id)
        r["closed_at"] = now()
    r = _mutate_jsonl("recommendations", "id", args.id, fn)
    if r is None:
        print(f"не найдено: {args.id}", file=sys.stderr)
        return 2
    print(f"{r['id']} -> {r['status']}")
    return 0


def cmd_resolve_forecast(args: argparse.Namespace) -> int:
    if args.outcome not in {"yes", "no"}:
        print("outcome: yes|no", file=sys.stderr)
        return 2
    existing = next((x for x in read_jsonl("forecasts") if x.get("id") == args.id), None)
    if existing is None:
        print(f"не найдено: {args.id}", file=sys.stderr)
        return 2
    if existing.get("status") == "resolved" and not args.force:
        print(f"{args.id}: уже закрыт (outcome={existing.get('outcome')}, brier={existing.get('brier')}); используй --force для пересмотра", file=sys.stderr)
        return 2
    def fn(r: dict[str, Any]) -> None:
        r.setdefault("history", []).append({"ts": now(), "event": f"resolved: {args.outcome}", "brier": round((float(r.get("probability", 0.5)) - (1.0 if args.outcome == "yes" else 0.0)) ** 2, 4), "note": args.note or ""})
        r["status"] = "resolved"
        r["outcome"] = args.outcome
        actual = 1.0 if args.outcome == "yes" else 0.0
        p = float(r.get("probability", 0.5))
        r["brier"] = round((p - actual) ** 2, 4)
        r["resolved_at"] = now()
        r["resolution_note"] = args.note or ""
    r = _mutate_jsonl("forecasts", "id", args.id, fn)
    if r is None:
        print(f"не найдено: {args.id}", file=sys.stderr)
        return 2
    print(f"{r['id']}: outcome={r['outcome']} brier={r['brier']}")
    return 0


def collect() -> dict[str, Any]:
    return {
        "entities": entities_all(),
        "events": read_jsonl("events"),
        "evidence": read_jsonl("evidence"),
        "edges": read_jsonl("edges"),
        "hypotheses": read_json("hypotheses").get("hypotheses", []),
        "recommendations": read_jsonl("recommendations"),
        "forecasts": read_jsonl("forecasts"),
    }


def cmd_update_edge(args: argparse.Namespace) -> int:
    rows = read_jsonl("edges")
    found = None
    for e in rows:
        if e.get("id") == args.id:
            changes: dict[str, Any] = {}
            if args.status is not None:
                changes["status"] = args.status
                e["status"] = args.status
            if args.confidence is not None:
                changes["confidence"] = args.confidence
                e["confidence"] = args.confidence
            if args.review_due is not None:
                changes["review_due"] = args.review_due
                e["review_due"] = args.review_due
            if args.evidence is not None:
                add = split_csv(args.evidence)
                e["evidence_ids"] = sorted(set(e.get("evidence_ids", []) + add))
                changes["evidence_added"] = add
            if args.counterevidence is not None:
                add = split_csv(args.counterevidence)
                e["counterevidence_ids"] = sorted(set(e.get("counterevidence_ids", []) + add))
                changes["counterevidence_added"] = add
            if args.note:
                changes["note"] = args.note
            if not changes:
                print("нечего менять", file=sys.stderr)
                return 2
            e.setdefault("history", []).append({"ts": now(), "by": args.by, "changes": changes})
            e["extracted_by"] = args.by
            found = e
            break
    if found is None:
        print(f"не найдено: {args.id}", file=sys.stderr)
        return 2
    write_jsonl("edges", rows)
    print(f"{found['id']} обновлено")
    return 0


def cmd_update_hypothesis(args: argparse.Namespace) -> int:
    data = read_json("hypotheses")
    found = None
    for h in data.get("hypotheses", []):
        if h.get("id") == args.id:
            changes: dict[str, Any] = {}
            if args.status is not None:
                changes["status"] = args.status
                h["status"] = args.status
            if args.posterior is not None:
                changes["posterior"] = args.posterior
                h["posterior"] = args.posterior
            if args.last_reviewed is not None:
                changes["last_reviewed"] = args.last_reviewed
                h["last_reviewed"] = args.last_reviewed
            if args.review_due is not None:
                changes["review_due"] = args.review_due
                h["review_due"] = args.review_due
            if args.evidence is not None:
                add = split_csv(args.evidence)
                h["evidence_ids"] = sorted(set(h.get("evidence_ids", []) + add))
                changes["evidence_added"] = add
            if args.falsifier is not None:
                changes["falsifier"] = args.falsifier
                h["falsifier"] = args.falsifier
            if args.test is not None:
                changes["test"] = args.test
                h["test"] = args.test
            if args.note:
                changes["note"] = args.note
            if not changes:
                print("нечего менять", file=sys.stderr)
                return 2
            h.setdefault("history", []).append({"ts": now(), "by": args.by, "changes": changes})
            found = h
            break
    if found is None:
        print(f"не найдено: {args.id}", file=sys.stderr)
        return 2
    data["updated_at"] = today()
    write_json("hypotheses", data)
    print(f"{found['id']} обновлено")
    return 0


def validate_all(verbose: bool = True) -> tuple[list[str], list[str]]:
    d = collect()
    errors: list[str] = []
    warnings: list[str] = []
    ent = {e.get("id") for e in d["entities"]}
    ids: dict[str, set[str]] = {}
    for name in ("events", "evidence", "edges", "hypotheses", "recommendations", "forecasts"):
        seen: set[str] = set()
        for r in d[name]:
            rid = str(r.get("id", ""))
            if not rid:
                errors.append(f"{name}: запись без id")
            if rid in seen:
                errors.append(f"{name}: дубль id {rid}")
            seen.add(rid)
        ids[name] = seen
    ev_ids = ids["events"]
    eid_ids = ids["evidence"]
    for e in d["events"]:
        check_date(e.get("date"), f"{e.get('id')}: date", errors)
        if not e.get("title"):
            errors.append(f"{e.get('id')}: нет title")
        if not e.get("source"):
            errors.append(f"{e.get('id')}: нет source")
        for x in e.get("entities", []):
            if ent and x not in ent:
                warnings.append(f"{e.get('id')}: неизвестная сущность {x}")
    for v in d["evidence"]:
        check_date(v.get("date"), f"{v.get('id')}: date", errors)
        rel = v.get("reliability")
        if not isinstance(rel, (int, float)) or not 0 <= rel <= 1:
            errors.append(f"{v.get('id')}: reliability должна быть 0..1")
        for x in v.get("event_ids", []):
            if x not in ev_ids:
                errors.append(f"{v.get('id')}: неизвестное событие {x}")
    for e in d["edges"]:
        if e.get("type") not in EDGE_TYPES:
            errors.append(f"{e.get('id')}: type {e.get('type')}")
        if e.get("status") not in EDGE_STATUS:
            errors.append(f"{e.get('id')}: status {e.get('status')}")
        conf = e.get("confidence")
        if not isinstance(conf, (int, float)) or not 0 <= conf <= 1:
            errors.append(f"{e.get('id')}: confidence 0..1")
        for side in ("cause", "effect"):
            if ent and e.get(side) not in ent:
                errors.append(f"{e.get('id')}: неизвестная сущность {side}={e.get(side)}")
        for x in e.get("evidence_ids", []) + e.get("counterevidence_ids", []):
            if x not in eid_ids:
                errors.append(f"{e.get('id')}: неизвестная улика {x}")
        if e.get("type") in {"CAUSES", "PREVENTS", "ENABLES"}:
            if not e.get("mechanism"):
                errors.append(f"{e.get('id')}: нет механизма (mechanism)")
            if not e.get("alternatives"):
                errors.append(f"{e.get('id')}: нет альтернатив")
            if not e.get("evidence_ids"):
                errors.append(f"{e.get('id')}: нет улик")
            if not e.get("falsifier"):
                errors.append(f"{e.get('id')}: нет фальсификатора")
        if e.get("status") == "supported" and not e.get("evidence_ids"):
            errors.append(f"{e.get('id')}: supported без улик")
        check_date(e.get("review_due"), f"{e.get('id')}: review_due", errors)
    for h in d["hypotheses"]:
        if h.get("status") not in HYP_STATUS:
            errors.append(f"{h.get('id')}: status {h.get('status')}")
        p = h.get("posterior")
        if p is not None and (not isinstance(p, (int, float)) or not 0 <= p <= 1):
            errors.append(f"{h.get('id')}: posterior 0..1")
        if not h.get("falsifier"):
            errors.append(f"{h.get('id')}: нет фальсификатора")
        if not h.get("test"):
            errors.append(f"{h.get('id')}: нет способа проверки")
        if not h.get("review_due"):
            errors.append(f"{h.get('id')}: нет review_due")
        if h.get("status") in {"supported", "refuted"} and not h.get("evidence_ids"):
            errors.append(f"{h.get('id')}: статус {h.get('status')} без улик")
        for x in h.get("evidence_ids", []):
            if x not in eid_ids:
                errors.append(f"{h.get('id')}: неизвестная улика {x}")
        check_date(h.get("review_due"), f"{h.get('id')}: review_due", errors)
    for r in d["recommendations"]:
        if r.get("status") not in REC_STATUS:
            errors.append(f"{r.get('id')}: status {r.get('status')}")
        if not r.get("metric"):
            errors.append(f"{r.get('id')}: нет метрики")
        if not r.get("deadline"):
            errors.append(f"{r.get('id')}: нет срока")
        check_date(r.get("deadline"), f"{r.get('id')}: deadline", errors)
        if not isinstance(r.get("probability"), (int, float)) or not 0 <= r["probability"] <= 1:
            errors.append(f"{r.get('id')}: probability 0..1")
    for f in d["forecasts"]:
        p = f.get("probability")
        if not isinstance(p, (int, float)) or not 0 <= p <= 1:
            errors.append(f"{f.get('id')}: probability 0..1")
        check_date(f.get("resolve_by"), f"{f.get('id')}: resolve_by", errors)
    # stale warnings
    t = today()
    for e in d["edges"]:
        if e.get("status") in {"proposed", "plausible", "supported", "contested"} and (e.get("review_due") or "") < t:
            warnings.append(f"{e.get('id')}: просрочен пересмотр ({e.get('review_due')})")
    for h in d["hypotheses"]:
        if h.get("status") in {"open", "contested", "weakening"} and (h.get("review_due") or "") < t:
            warnings.append(f"{h.get('id')}: просрочен пересмотр ({h.get('review_due')})")
    for r in d["recommendations"]:
        if r.get("status") in {"proposed", "accepted", "in_progress"} and (r.get("deadline") or "") < t:
            warnings.append(f"{r.get('id')}: срок прошёл ({r.get('deadline')}), статус {r.get('status')}")
    if verbose:
        for w in warnings:
            print(f"WARN {w}")
        for e in errors:
            print(f"ERROR {e}")
    return errors, warnings


def cmd_validate(args: argparse.Namespace) -> int:
    errors, warnings = validate_all(verbose=True)
    print(f"validate: ошибок {len(errors)}, предупреждений {len(warnings)}")
    return 1 if errors else 0


def brier_stats() -> dict[str, Any]:
    rows = [f for f in read_jsonl("forecasts") if f.get("status") == "resolved" and f.get("brier") is not None]
    if not rows:
        return {"n": 0, "brier": None}
    b = sum(float(r["brier"]) for r in rows) / len(rows)
    return {"n": len(rows), "brier": round(b, 4)}


def stats_dict() -> dict[str, Any]:
    d = collect()
    t = today()
    return {
        "generated_at": today(),
        "entities": len(d["entities"]),
        "events": len(d["events"]),
        "evidence": len(d["evidence"]),
        "edges": len(d["edges"]),
        "hypotheses": len(d["hypotheses"]),
        "recommendations": len(d["recommendations"]),
        "forecasts": len(d["forecasts"]),
        "edges_by_status": {s: sum(1 for e in d["edges"] if e.get("status") == s) for s in sorted(EDGE_STATUS)},
        "hyps_by_status": {s: sum(1 for h in d["hypotheses"] if h.get("status") == s) for s in sorted(HYP_STATUS)},
        "recs_by_status": {s: sum(1 for r in d["recommendations"] if r.get("status") == s) for s in sorted(REC_STATUS)},
        "open_recs": sum(1 for r in d["recommendations"] if r.get("status") in {"proposed", "accepted", "in_progress"}),
        "blocked_recs": sum(1 for r in d["recommendations"] if r.get("status") == "blocked"),
        "stale_edges": sum(1 for e in d["edges"] if (e.get("review_due") or "") < t and e.get("status") in {"proposed", "plausible", "supported", "contested"}),
        "stale_hypotheses": sum(1 for h in d["hypotheses"] if (h.get("review_due") or "") < t and h.get("status") in {"open", "contested", "weakening"}),
        "overdue_recs": sum(1 for r in d["recommendations"] if (r.get("deadline") or "") < t and r.get("status") in {"proposed", "accepted", "in_progress"}),
        "brier": brier_stats(),
    }


def cmd_stats(args: argparse.Namespace) -> int:
    s = stats_dict()
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
    else:
        print(f"Причинная тетрадь на {s['generated_at']}")
        print(f"сущностей {s['entities']}, событий {s['events']}, улик {s['evidence']}, рёбер {s['edges']}, гипотез {s['hypotheses']}, рекомендаций {s['recommendations']}, прогнозов {s['forecasts']}")
        print(f"открытых рекомендаций {s['open_recs']}, заблокированных {s['blocked_recs']}, просроченных {s['overdue_recs']}")
        print(f"рёбра: {s['edges_by_status']}")
        print(f"гипотезы: {s['hyps_by_status']}")
        print(f"Brier: {s['brier']}")
    return 0


def rebuild() -> None:
    d = collect()
    graph = {
        "generated_at": today(),
        "nodes": d["entities"],
        "edges": d["edges"],
        "hypotheses": d["hypotheses"],
    }
    (DATA / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rebuild_weekly()


def cmd_rebuild(args: argparse.Namespace) -> int:
    rebuild()
    print("graph.json и weekly-causal.md пересобраны")
    return 0


def _week_window(days: int = 7) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def rebuild_weekly(d: date | None = None) -> None:
    ds = collect()
    today_s = (d or date.today()).isoformat()
    since = (d or date.today()) - timedelta(days=7)
    since_s = since.isoformat()
    lines: list[str] = [
        f"# Причинный срез · {today_s}",
        "",
        "> Производная витрина из `analysis/causal/` (не редактировать вручную).",
        "> Для недельного отчёта агент добавляет интерпретацию и решения владельца.",
        "",
        "## 1. Проверка прошлых рекомендаций",
        "",
    ]
    open_recs = [r for r in ds["recommendations"] if r.get("status") in {"proposed", "accepted", "in_progress", "blocked", "partial"}]
    if open_recs:
        lines.append("| ID | Что сделать | Домен | Статус | Срок | Метрика | Повторы |")
        lines.append("|---|---|---|---|---|---|---:|")
        for r in open_recs:
            lines.append(f"| {r.get('id')} | {r.get('action','')} | {r.get('domain','')} | {r.get('status','')} | {r.get('deadline','')} | {r.get('metric','')} | {r.get('repeat_count',0)} |")
    else:
        lines.append("Открытых рекомендаций нет.")
    lines += ["", "## 2. Что произошло за неделю (события)", ""]
    evs = [e for e in ds["events"] if since_s < (e.get("date") or "") <= today_s]
    if evs:
        for e in evs:
            lines.append(f"- **{e.get('date')} · {e.get('title')}** — {e.get('detail','')} `{e.get('id')}`")
    else:
        lines.append("Новых событий в окне нет.")
    lines += ["", "## 3. ACH / гипотезы", ""]
    open_hyps = [h for h in ds["hypotheses"] if h.get("status") in {"open", "contested", "weakening"}]
    if open_hyps:
        lines.append("| ID | Вопрос | Уверенность | Что опровергнет | Пересмотр |")
        lines.append("|---|---|---:|---|---|")
        for h in open_hyps:
            lines.append(f"| {h.get('id')} | {h.get('question','')} | {h.get('posterior','')} | {h.get('falsifier','')} | {h.get('review_due','')} |")
    else:
        lines.append("Открытых гипотез нет.")
    done_h = [h for h in ds["hypotheses"] if h.get("status") in {"supported", "refuted", "superseded"}]
    if done_h:
        lines.append("")
        lines.append("Подтверждённые / опровергнутые / заменённые: " + ", ".join(f"{h.get('id')} ({h.get('status')})" for h in done_h))
    lines += ["", "### Рёбра (все)", ""]
    if ds["edges"]:
        lines.append("| ID | Причина → следствие | Тип | Статус | Уверенность |")
        lines.append("|---|---|---|---|---:|")
        for e in ds["edges"]:
            lines.append(f"| {e.get('id')} | {e.get('cause')} → {e.get('effect')} | {e.get('type')} | {e.get('status')} | {e.get('confidence')} |")
    else:
        lines.append("Рёбер нет.")
    lines += ["", "## 4. Рекомендации на следующую неделю (черновик, ≤3)", ""]
    active = [r for r in ds["recommendations"] if r.get("status") in {"proposed", "accepted", "in_progress"}]
    active.sort(key=lambda r: (-(float(r.get("probability", 0.5)) * (6 - max(0, min(5, int(r.get("priority", 3)))))), r.get("deadline") or "9999"))
    if active:
        for r in active[:3]:
            lines.append(f"- `{r.get('id')}` {r.get('action','')} — метрика: {r.get('metric','')}; срок: {r.get('deadline','')}; вероятность: {r.get('probability','')}")
    else:
        lines.append("Нет активных рекомендаций.")
    lines += ["", "## 5. Прогнозы", ""]
    open_f = [f for f in ds["forecasts"] if f.get("status") == "open"]
    if open_f:
        for f in open_f:
            lines.append(f"- `{f.get('id')}` {f.get('question','')} — {f.get('probability','')} к {f.get('resolve_by','')}")
    else:
        lines.append("Открытых прогнозов нет.")
    lines += ["", "## 6. Что изменилось, блокеры и невыполнимое", ""]
    blockers = [r for r in ds["recommendations"] if r.get("status") == "blocked" or (r.get("deadline") or "") < today_s and r.get("status") in {"proposed", "accepted", "in_progress"}]
    if blockers:
        for r in blockers:
            lines.append(f"- `{r.get('id')}` {r.get('action','')} — {r.get('status','')}; {r.get('outcome','') or 'ждёт решения/срока'}")
    else:
        lines.append("Блокеров и просроченных рекомендаций нет.")
    stale_e = [e for e in ds["edges"] if (e.get("review_due") or "") < today_s and e.get("status") != "retired"]
    if stale_e:
        lines.append("")
        lines.append("Просрочен пересмотр рёбер: " + ", ".join(str(e.get("id")) for e in stale_e))
    lines.append("")
    (DATA / "weekly-causal.md").write_text("\n".join(lines), encoding="utf-8")


def cmd_weekly(args: argparse.Namespace) -> int:
    rebuild_weekly()
    print((DATA / "weekly-causal.md").read_text(encoding="utf-8"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Causal Ledger «Дневника»")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="создать файлы слоя").set_defaults(func=cmd_init)

    e = sub.add_parser("add-event", help="добавить событие-факт")
    e.add_argument("--date", default="")
    e.add_argument("--type", default="event")
    e.add_argument("--title", required=True)
    e.add_argument("--detail", default="")
    e.add_argument("--entities", default="")
    e.add_argument("--source", required=True)
    e.add_argument("--importance", type=int, default=3)
    e.set_defaults(func=cmd_add_event)

    v = sub.add_parser("add-evidence", help="добавить улику")
    v.add_argument("--date", default="")
    v.add_argument("--ref", required=True)
    v.add_argument("--claim", required=True)
    v.add_argument("--event-id", default="")
    v.add_argument("--reliability", type=float, required=True)
    v.add_argument("--directness", default="direct")
    v.add_argument("--independence-group", default="")
    v.add_argument("--diagnosticity", default="")
    v.add_argument("--extracted-by", default="human")
    v.add_argument("--note", default="")
    v.set_defaults(func=cmd_add_evidence)

    g = sub.add_parser("add-edge", help="добавить причинное ребро")
    g.add_argument("--cause", required=True)
    g.add_argument("--effect", required=True)
    g.add_argument("--type", default="CAUSES")
    g.add_argument("--polarity", default="positive")
    g.add_argument("--lag-days", type=int, default=0)
    g.add_argument("--mechanism", required=True)
    g.add_argument("--status", default="proposed")
    g.add_argument("--confidence", type=float, required=True)
    g.add_argument("--evidence", default="")
    g.add_argument("--counterevidence", default="")
    g.add_argument("--alternatives", required=True)
    g.add_argument("--confounders", default="")
    g.add_argument("--falsifier", required=True)
    g.add_argument("--domain", default="")
    g.add_argument("--source", default="")
    g.add_argument("--review-due", required=True)
    g.add_argument("--extracted-by", default="agent")
    g.set_defaults(func=cmd_add_edge)

    h = sub.add_parser("add-hypothesis", help="добавить гипотезу")
    h.add_argument("--id", default="")
    h.add_argument("--question", required=True)
    h.add_argument("--statement", required=True)
    h.add_argument("--domain", default="")
    h.add_argument("--status", default="open")
    h.add_argument("--posterior", type=float)
    h.add_argument("--alternatives", default="")
    h.add_argument("--evidence", default="")
    h.add_argument("--falsifier", required=True)
    h.add_argument("--test", required=True)
    h.add_argument("--created-at", default="")
    h.add_argument("--last-reviewed", default="")
    h.add_argument("--review-due", required=True)
    h.add_argument("--source", default="")
    h.set_defaults(func=cmd_add_hypothesis)

    r = sub.add_parser("add-recommendation", help="добавить рекомендацию в ledger")
    r.add_argument("--date", default="")
    r.add_argument("--action", required=True)
    r.add_argument("--domain", default="")
    r.add_argument("--claim-id", default="")
    r.add_argument("--expected-effect", default="")
    r.add_argument("--metric", required=True)
    r.add_argument("--baseline", default="")
    r.add_argument("--target", required=True)
    r.add_argument("--probability", type=float, required=True)
    r.add_argument("--effort", default="low")
    r.add_argument("--deadline", required=True)
    r.add_argument("--status", default="proposed")
    r.add_argument("--priority", type=int, default=3)
    r.add_argument("--source", default="")
    r.add_argument("--external-ref", default="")
    r.add_argument("--outcome", default="")
    r.add_argument("--repeat-count", type=int, default=0)
    r.set_defaults(func=cmd_add_recommendation)

    f = sub.add_parser("add-forecast", help="добавить прогноз")
    f.add_argument("--date", default="")
    f.add_argument("--question", required=True)
    f.add_argument("--probability", type=float, required=True)
    f.add_argument("--resolve-by", required=True)
    f.add_argument("--domain", default="")
    f.add_argument("--source", default="")
    f.set_defaults(func=cmd_add_forecast)

    c = sub.add_parser("close-rec", help="закрыть рекомендацию исходом")
    c.add_argument("--id", required=True)
    c.add_argument("--status", required=True, choices=sorted(REC_STATUS))
    c.add_argument("--outcome", default="")
    c.add_argument("--realized-effect", default=None)
    c.add_argument("--evidence-id", default="")
    c.add_argument("--by", default="agent")
    c.set_defaults(func=cmd_close_rec)

    rf = sub.add_parser("resolve-forecast", help="закрыть прогноз и посчитать Brier")
    rf.add_argument("--id", required=True)
    rf.add_argument("--outcome", required=True, choices=["yes", "no"])
    rf.add_argument("--note", default="")
    rf.add_argument("--force", action="store_true")
    rf.set_defaults(func=cmd_resolve_forecast)

    ue = sub.add_parser("update-edge", help="обновить статус/уверенность/улики ребра")
    ue.add_argument("--id", required=True)
    ue.add_argument("--status", choices=sorted(EDGE_STATUS))
    ue.add_argument("--confidence", type=float)
    ue.add_argument("--review-due")
    ue.add_argument("--evidence", default=None)
    ue.add_argument("--counterevidence", default=None)
    ue.add_argument("--note", default="")
    ue.add_argument("--by", default="agent")
    ue.set_defaults(func=cmd_update_edge)

    uh = sub.add_parser("update-hypothesis", help="обновить статус/вероятность/улики гипотезы")
    uh.add_argument("--id", required=True)
    uh.add_argument("--status", choices=sorted(HYP_STATUS))
    uh.add_argument("--posterior", type=float)
    uh.add_argument("--last-reviewed")
    uh.add_argument("--review-due")
    uh.add_argument("--evidence", default=None)
    uh.add_argument("--falsifier", default=None)
    uh.add_argument("--test", default=None)
    uh.add_argument("--note", default="")
    uh.add_argument("--by", default="agent")
    uh.set_defaults(func=cmd_update_hypothesis)

    v = sub.add_parser("validate", help="проверить схему и ссылки")
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("stats", help="сводка")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_stats)

    sub.add_parser("rebuild", help="пересобрать graph.json и weekly-causal.md").set_defaults(func=cmd_rebuild)

    w = sub.add_parser("weekly", help="напечатать недельный срез")
    w.set_defaults(func=cmd_weekly)
    return p


def main() -> int:
    p = build_parser()
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
