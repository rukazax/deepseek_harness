#!/usr/bin/env python3
"""Синхронизация уровней reasoning для локальных моделей Hermes (Mac).

Читает chat-template каждого staged GGUF и определяет реально поддерживаемые
уровни reasoning_effort, затем:
  ~/.hermes/local-reasoning-efforts.json — словарь моделей (его читает плагин
      x1o-reasoning-efforts, который подменяет explicit_route_efforts);
  config.yaml → model_overrides.llamacpp.<model>.supports_reasoning: false для
      моделей, чей шаблон вообще не принимает reasoning_effort (контрол скрыт).

Запускается как rukazax (HERMES_HOME=/Users/rukazax/.hermes), идемпотентно;
повторный прогон без изменений в файлах моделей не перечитывает GGUF.
Использование: python3 sync_reasoning_efforts.py [--dry-run]
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HOME = Path(os.environ.get("HERMES_HOME", "/Users/rukazax/.hermes"))
MODELS_DIR = HOME / "models"
STATE_FILE = HOME / "local-reasoning-efforts.json"

LADDER = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]
DROP = {"off", "disable", "disabled"}

SKIP_PATTERNS = [
    re.compile(r"(?:^|[-_.])mmproj(?:[-_.]|$)", re.IGNORECASE),
    re.compile(r"^mtp[-_.]", re.IGNORECASE),
]
SPLIT_RE = re.compile(r"-\d{5}-of-\d{5}$", re.IGNORECASE)


def staged_models() -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for p in sorted(MODELS_DIR.glob("*.gguf")):
        if any(r.search(p.stem) for r in SKIP_PATTERNS):
            continue
        m = SPLIT_RE.search(p.stem)
        if m:
            if "-00001-of-" not in p.stem:
                continue
            base = SPLIT_RE.sub("", p.stem)
            total = int(m.group(0).split("-of-")[1])
            if not all((MODELS_DIR / f"{base}-{i:05d}-of-{total:05d}.gguf").exists()
                       for i in range(1, total + 1)):
                print(f"skip incomplete split: {p.name}")
                continue
        mid = SPLIT_RE.sub("", p.stem)
        if mid in seen:
            continue
        seen.add(mid)
        out.append((mid, p))
    return out


def read_head(path: Path) -> str:
    """Chat-template лежит в метаданных GGUF (обычно ~8–12 МБ от начала)."""
    size = path.stat().st_size
    for cap in (32, 96, 256):
        if size <= cap * 1024 * 1024 and cap < 256:
            n = size
        else:
            n = cap * 1024 * 1024
        with open(path, "rb") as f:
            data = f.read(n)
        if b"chat_template" in data or n >= size:
            return data.decode("utf-8", "ignore")
    return data.decode("utf-8", "ignore")


def extract_levels(text: str) -> tuple[list[str] | None, str]:
    """(levels, status) where status is 'ok' | 'unknown' | 'none'."""
    has_token = "reasoning_effort" in text
    found: set[str] = set()
    matched = False

    for m in re.finditer(r"reasoning_effort[^%]{0,200}?not\s+in\s*\(([^)]*)\)", text):
        items = re.findall(r"['\"]([a-zA-Z_]+)['\"]", m.group(1))
        if items:
            matched = True
            found.update(i.lower() for i in items)

    for m in re.finditer(r"(?:effort_map|reasoning_effort_map)\s*=\s*\{([^}]*)\}", text):
        items = re.findall(r"['\"]([a-zA-Z_]+)['\"]\s*:", m.group(1))
        if items:
            matched = True
            found.update(i.lower() for i in items)

    if not matched:
        return None, ("unknown" if has_token else "none")
    levels = [lv for lv in LADDER if lv in found and lv not in DROP]
    if not levels:
        return None, "unknown"
    return levels, "ok"


def fingerprint(models: list[tuple[str, Path]]) -> dict[str, list[int]]:
    fp: dict[str, list[int]] = {}
    for mid, p in models:
        try:
            st = p.stat()
            fp[mid] = [st.st_size, st.st_mtime_ns]
        except OSError:
            pass
    return fp


def main() -> int:
    dry = "--dry-run" in sys.argv
    staged = staged_models()
    fp = fingerprint(staged)

    old_state: dict = {}
    if STATE_FILE.exists():
        try:
            old_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            old_state = {}

    if not dry and old_state.get("fingerprint") == fp:
        models = old_state.get("models") or {}
        hidden = old_state.get("hidden") or []
        print("models unchanged; skipping template scan")
    else:
        models = {}
        hidden = []
        for mid, p in staged:
            try:
                levels, status = extract_levels(read_head(p))
            except Exception as e:  # noqa: BLE001
                levels, status = None, f"error: {e}"
            if status == "ok":
                models[mid] = levels or []
                print(f"{mid}: {levels}  (parsed)")
            elif status == "none":
                hidden.append(mid)
                print(f"{mid}: HIDDEN (chat template has no reasoning_effort)")
            else:
                print(f"{mid}: UNKNOWN ({status}) — leaving default ladder")

    if dry:
        return 0

    data = {
        "generated_by": "x1o sync-reasoning-efforts",
        "fingerprint": fp,
        "models": models,
        "hidden": hidden,
    }
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    old = STATE_FILE.read_text() if STATE_FILE.exists() else ""
    if old.strip() != payload.strip():
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(payload + "\n", encoding="utf-8")
        os.replace(tmp, STATE_FILE)
        print("state file updated:", STATE_FILE)
    else:
        print("state file unchanged")

    from hermes_cli.config import load_config, save_config

    cfg = load_config()
    mo = cfg.get("model_overrides")
    if not isinstance(mo, dict):
        mo = {}
        cfg["model_overrides"] = mo
    lmo = mo.get("llamacpp")
    if not isinstance(lmo, dict):
        lmo = {}
        mo["llamacpp"] = lmo
    want = {m: {"supports_reasoning": False} for m in hidden}
    if lmo != want:
        mo["llamacpp"] = want
        save_config(cfg)
        print("config updated: model_overrides.llamacpp =", sorted(want))
    else:
        print("config unchanged")

    providers = cfg.get("providers")
    if isinstance(providers, dict) and "llamacpp" in providers:
        print("WARNING: providers.llamacpp present in config — remove it (shadows managed runtime)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
