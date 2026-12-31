"""local-autorouter — Hermes plugin: автозапуск и статус локального AutoRouter (Blood).

AutoRouter (порт 8801) — OpenAI-совместимый агрегатор локальных LLM MacBook.
Плагин при загрузке Hermes проверяет /health и, если AutoRouter не запущен,
поднимает его (бинарь + конфиг ai-nas), а также даёт инструмент autorouter_status.
Ядро Hermes не меняется (правило 61).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request

BASE = (os.environ.get("LOCAL_AUTOROUTER_URL") or "http://127.0.0.1:8801").rstrip("/")
BIN = os.environ.get("LOCAL_AUTOROUTER_BIN") or "/Users/ai-nas/LLM/engines/autorouter/autorouter"
CFG = os.environ.get("LOCAL_AUTOROUTER_CONFIG") or "/Users/ai-nas/LLM/configs/autorouter.json"
LOG = os.path.expanduser("~/.hermes/logs/autorouter-plugin.log")


def _health(timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=timeout) as r:
            return r.status == 200 and r.read().decode("utf-8", "replace").strip() == "ok"
    except Exception:
        return False


def _ensure_running() -> str:
    if _health():
        return "already running"
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        log = open(LOG, "ab")
        subprocess.Popen(
            [BIN, "--host", "0.0.0.0", "--port", "8801", "--config", CFG],
            stdout=log, stderr=log, stdin=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
        for _ in range(30):
            time.sleep(0.5)
            if _health():
                return "started"
        return "start attempted, health not ok"
    except Exception as e:
        return f"start failed: {e}"


def _status(params=None, **kwargs):
    del params, kwargs
    try:
        with urllib.request.urlopen(BASE + "/v1/models", timeout=5) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        ids = [m.get("id") for m in d.get("data", [])]
        return json.dumps({"success": True, "health": _health(), "models": ids, "url": BASE}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)}, ensure_ascii=False)


def register(ctx):
    state = _ensure_running()
    try:
        ctx.register_tool(
            name="autorouter_status",
            toolset="local_autorouter",
            schema={
                "name": "autorouter_status",
                "description": "Статус локального AutoRouter на MacBook (health, список моделей)",
                "type": "object",
                "properties": {},
            },
            handler=_status,
        )
    except Exception:
        pass
    try:
        ctx.register_hook("on_session_start", lambda **kw: _ensure_running())
    except Exception:
        pass
    try:
        ctx.logger.info("local-autorouter: %s", state)
    except Exception:
        pass
