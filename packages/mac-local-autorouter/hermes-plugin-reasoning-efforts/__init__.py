"""x1o-reasoning-efforts — per-model reasoning levels for local llama.cpp models.

Hermes resolves a model's supported reasoning_effort levels from the shipped local
model catalog; sideloaded GGUF models have no catalog entry, so their picker shows
the full ladder (including levels the chat template rejects). This plugin patches
``agent.reasoning_effort.explicit_route_efforts`` at runtime with values generated
from each staged GGUF's chat template (``~/.hermes/local-reasoning-efforts.json``,
written by ``~/.hermes/scripts/sync-reasoning-efforts.py``). No core files change.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

_HOME = Path(os.environ.get("HERMES_HOME") or (Path.home() / ".hermes"))
_STATE = _HOME / "local-reasoning-efforts.json"
_LOCK = threading.Lock()
_CACHE: dict = {"mtime": None, "data": {}}
_PROVIDERS = {"llamacpp", "local"}


def _load() -> dict:
    try:
        st = _STATE.stat()
    except OSError:
        return {}
    with _LOCK:
        if _CACHE["mtime"] != st.st_mtime:
            try:
                data = json.loads(_STATE.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:  # a broken file must never break the picker
                logger.warning("x1o-reasoning-efforts: cannot read %s", _STATE, exc_info=True)
                data = {}
            _CACHE["data"] = data
            _CACHE["mtime"] = st.st_mtime
        return _CACHE["data"]


def _levels_for(provider: str | None, model: str | None) -> tuple[str, ...] | None:
    if (provider or "").strip().lower() not in _PROVIDERS:
        return None
    models = _load().get("models")
    if not isinstance(models, dict) or not model:
        return None
    lv = models.get(model)
    if not isinstance(lv, list) or not lv:
        return None
    levels = [str(x) for x in lv if str(x)]
    if "none" not in levels:
        levels.insert(0, "none")
    return tuple(levels)


def _install() -> None:
    try:
        from agent import reasoning_effort as re_mod
    except Exception:
        logger.warning("x1o-reasoning-efforts: cannot import agent.reasoning_effort", exc_info=True)
        return
    if getattr(re_mod, "_x1o_efforts_patched", False):
        return
    orig = re_mod.explicit_route_efforts

    def patched(provider=None, model=None, base_url=None, config=None, entries=None):
        lv = _levels_for(provider, model)
        if lv is not None:
            return lv
        return orig(provider, model, base_url, config, entries)

    patched.__name__ = getattr(orig, "__name__", "explicit_route_efforts")
    patched.__doc__ = getattr(orig, "__doc__", None)
    re_mod.explicit_route_efforts = patched
    re_mod._x1o_efforts_patched = True
    logger.info("x1o-reasoning-efforts: active for %d local models", len((_load().get("models") or {})))


def register(ctx=None) -> None:
    _install()
