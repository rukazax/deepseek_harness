#!/usr/bin/env python3
"""x1o_bridge.py — мост между Pi coding agent / PI WEB и DeepSeek Harness (DSH).

Только stdlib Python 3.12. Секреты (entry-token DSH, cookie) не печатаются,
cookie живёт только в памяти процесса; временных cookie-файлов не создаётся.

CLI (через /usr/local/bin/agent-link):
  agent-link list [--json]
  agent-link send --to <dsh:<id>|dsh:last|pi:<id>|pi:last|pi:new> --text <text|-> [--wait] [--timeout N] [--from <id>] [--cwd <cwd>]
  agent-link result --to <target> [--wait] [--timeout N] [--json]
  agent-link search-sessions <query> [--limit N] [--scope dsh|pi|all] [--json]
  agent-link health [--json]

Адресация и окружение:
  DSH_SESSION_ID / PI_SESSION_ID — если --from не задан, берётся оттуда;
  /var/lib/x1o-bridge/state.json — last_dsh, last_pi (псевдонимы dsh:last / pi:last).
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import http.client
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

# --------------------------------------------------------------------------
# Конфигурация (все пути/порты проверены на VPS x1o.ru 2026-12-16)
# --------------------------------------------------------------------------
DSH_BASE = os.environ.get("X1O_DSH_BASE", "http://127.0.0.1:3080")
DSH_HOST = os.environ.get("X1O_DSH_HOST", "127.0.0.1:3080")
PI_BASE = os.environ.get("X1O_PI_BASE", "http://127.0.0.1:8504")
PI_PREFIX = "/api/machines/local"
# Версия PI WEB, на которой проверен внутренний HTTP API моста.
# При обновлении PI WEB см. /opt/pi-agent/PLUGIN_API_MIGRATION.md и прогони test_bridge.py.
TESTED_PI_WEB_VERSION = "1.202612.4"
LIGHTRAG_URL = os.environ.get("X1O_LIGHTRAG_URL", "http://127.0.0.1:9621")
MEMORY_STATS_URL = os.environ.get("X1O_MEMORY_STATS_URL", "http://127.0.0.1:3080/api/memory-hub/stats")
MEMORY_ANALYSIS_URL = os.environ.get("X1O_MEMORY_ANALYSIS_URL", "http://127.0.0.1:3080/api/memory-hub/analysis")
MEMORY_GRAPH_URL = os.environ.get("X1O_MEMORY_GRAPH_URL", "http://127.0.0.1:3080/api/memory-hub/graph")
MEMORY_SAVED_URL = os.environ.get("X1O_MEMORY_SAVED_URL", "http://127.0.0.1:9098/api/memory/saved")
MEMORY_DELETE_URL = os.environ.get("X1O_MEMORY_DELETE_URL", "http://127.0.0.1:9098/api/memory/delete")

STATE_DIR = pathlib.Path(os.environ.get("X1O_BRIDGE_STATE_DIR", "/var/lib/x1o-bridge"))
STATE_FILE = STATE_DIR / "state.json"
STATE_LOCK = STATE_DIR / ".state.lock"

DSH_SESSIONS_DIR = pathlib.Path(os.environ.get("X1O_DSH_SESSIONS", "/root/.dsh/sessions"))
PI_SESSIONS_DIR = pathlib.Path(os.environ.get("X1O_PI_SESSIONS", "/root/.pi/agent/sessions"))
MEMORY_DB = os.environ.get("X1O_MEMORY_DB", "/root/.dsh/memory/ctxdb.sqlite")
DSH_OPS = "/usr/local/sbin/x1o-dsh-ops"
WATCHDOG = "/usr/local/sbin/x1o-hang-watchdog"
CANARY_URL = os.environ.get("X1O_DSH_CANARY_URL", "https://x1o.ru/dsh/")
KB_CLI = "/usr/local/bin/kb"
BOOKS_CLI = "/usr/local/bin/books"
ENCYCLOPEDIA_CLI = "/usr/local/bin/encyclopedia"
CACHE_CLI = "/usr/local/bin/cache"
BOARD_CLI = "/usr/local/bin/board"

DEFAULT_TIMEOUT = 180
DSH_WAIT_WINDOW_MS = 15000

# --------------------------------------------------------------------------
# Ошибки и утилиты
# --------------------------------------------------------------------------


class BridgeError(Exception):
    pass


class DshRpcError(BridgeError):
    def __init__(self, method: str, code: str, message: str, http_status: int | None = None):
        self.method = method
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(f"{method}: {code}: {message}")


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _iso_from_ms(ms) -> str:
    try:
        return dt.datetime.fromtimestamp(float(ms) / 1000.0, tz=dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except Exception:
        return ""


def clip(text: str, limit: int = 12000) -> str:
    text = "" if text is None else str(text)
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [обрезано, всего {len(text)} символов]"


def _http_request(url: str, *, method: str = "GET", body=None, headers=None, timeout: float = 20, follow_redirects: bool = True):
    """Вернуть (status, headers, bytes). Не логирует URL с query (там может быть токен)."""
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    handlers = []
    if not follow_redirects:
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        handlers.append(_NoRedirect())
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        try:
            data = exc.read()
        except Exception:
            data = b""
        return exc.code, dict(exc.headers or {}), data


def http_json(url: str, *, method: str = "GET", payload=None, timeout: float = 20, follow_redirects: bool = True):
    data = None
    headers = {"Accept": "application/json", "User-Agent": "x1o-agent-link/1.0"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    status, _hdrs, raw = _http_request(url, method=method, body=data, headers=headers, timeout=timeout,
                                       follow_redirects=follow_redirects)
    try:
        parsed = json.loads(raw.decode("utf-8", "replace")) if raw else None
    except json.JSONDecodeError:
        parsed = None
    if status >= 400:
        err = ""
        if isinstance(parsed, dict):
            err = str(parsed.get("error") or parsed.get("message") or "")
        raise BridgeError(f"HTTP {status} {url}: {clip(err or raw.decode('utf-8', 'replace'), 300)}")
    return parsed if parsed is not None else {}


def http_status(url: str, timeout: float = 8, follow_redirects: bool = True):
    """(code, latency_ms) для health/canary; сетевые ошибки → (0, latency)."""
    t0 = time.monotonic()
    try:
        code, _h, _raw = _http_request(url, timeout=timeout, follow_redirects=follow_redirects,
                                       headers={"User-Agent": "x1o-agent-link/1.0"})
        return code, round((time.monotonic() - t0) * 1000, 1)
    except Exception:
        return 0, round((time.monotonic() - t0) * 1000, 1)


def run_cli(argv: list[str], timeout: float = 60, input_text: str | None = None):
    """Запустить CLI, вернуть (rc, stdout, stderr). Таймаут/ошибка не выбрасывает исключение."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=input_text,
                           env={**os.environ, "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"})
        return p.returncode, p.stdout or "", p.stderr or ""
    except FileNotFoundError:
        return 127, "", f"команда не найдена: {argv[0]}"
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, (err + f"\nтаймаут {timeout:g} с").strip()
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


# --------------------------------------------------------------------------
# DSH owner API
# --------------------------------------------------------------------------
_cookie_cache = {"cookie": "", "ts": 0.0}


def dsh_entry_token() -> str:
    """Последний entry-token из журнала dsh. Значение не печатается и не логируется."""
    try:
        p = subprocess.run(["journalctl", "-u", "dsh", "-o", "cat", "--no-pager"],
                           capture_output=True, text=True, timeout=20)
        text = p.stdout or ""
    except subprocess.TimeoutExpired as exc:
        raise BridgeError("journalctl -u dsh: таймаут 20 с") from exc
    except Exception as exc:  # noqa: BLE001
        raise BridgeError(f"journalctl -u dsh: {exc}") from exc
    tokens = re.findall(r"https://x1o\.ru/dsh/\?token=([^\s]+)", text)
    if not tokens:
        raise BridgeError("entry-token DSH не найден в журнале dsh (dsh не перезапускался?)")
    return tokens[-1]


def dsh_cookie(force: bool = False) -> str:
    """Cookie для owner API через GET /connect?token=... (только в памяти)."""
    if not force and _cookie_cache["cookie"] and time.time() - _cookie_cache["ts"] < 300:
        return _cookie_cache["cookie"]
    token = dsh_entry_token()
    conn = http.client.HTTPConnection("127.0.0.1", 3080, timeout=20)
    try:
        conn.request("GET", f"/connect?token={urllib.parse.quote(token, safe='')}&interactions=none",
                     headers={"Host": DSH_HOST})
        resp = conn.getresponse()
        resp.read()  # тело не нужно, не логируем
        set_cookies = [v for (k, v) in resp.getheaders() if k.lower() == "set-cookie"]
        pairs = []
        for raw in set_cookies:
            first = raw.split(";", 1)[0].strip()
            if "=" in first:
                pairs.append(first)
        if not pairs:
            raise BridgeError("cookie DSH не получена (token устарел? dsh не запущен?)")
        cookie = "; ".join(pairs)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    _cookie_cache["cookie"] = cookie
    _cookie_cache["ts"] = time.time()
    return cookie


def dsh_rpc(method: str, args, timeout: float = 60, _retry: bool = True):
    """POST /api/<method> owner API. Возвращает result.value или бросает DshRpcError."""
    body = json.dumps({"type": "client-request", "rpcId": str(uuid.uuid4()),
                       "method": method, "payload": {"args": args}}, ensure_ascii=False).encode("utf-8")
    try:
        cookie = dsh_cookie()
    except BridgeError:
        raise
    conn = http.client.HTTPConnection("127.0.0.1", 3080, timeout=max(5.0, float(timeout)))
    try:
        conn.request("POST", f"/api/{method}", body=body,
                     headers={"Content-Type": "application/json", "Host": DSH_HOST, "Cookie": cookie})
        resp = conn.getresponse()
        raw = resp.read()
        status = resp.status
    except Exception as exc:  # noqa: BLE001
        conn.close()
        raise BridgeError(f"DSH {method}: сеть/таймаут ({exc})") from exc
    finally:
        try:
            conn.close()
        except Exception:
            pass
    if status in (401, 403) and _retry:
        _cookie_cache["cookie"] = ""
        return dsh_rpc(method, args, timeout=timeout, _retry=False)
    try:
        data = json.loads(raw.decode("utf-8", "replace")) if raw else {}
    except json.JSONDecodeError as exc:
        if status >= 400:
            raise DshRpcError(method, f"http-{status}", clip(raw.decode("utf-8", "replace"), 300), status) from exc
        raise BridgeError(f"DSH {method}: не-JSON ответ (HTTP {status})") from exc
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, dict):
        if status >= 400:
            err = (data.get("error") if isinstance(data, dict) else None) or {}
            raise DshRpcError(method, str(err.get("code") or f"http-{status}"),
                              clip(str(err.get("message") or raw.decode("utf-8", "replace")), 300), status)
        raise BridgeError(f"DSH {method}: неожиданный ответ (HTTP {status})")
    if not result.get("ok"):
        err = result.get("error") or {}
        raise DshRpcError(method, str(err.get("code") or "error"),
                          clip(str(err.get("message") or ""), 400), status)
    return result.get("value")


# --------------------------------------------------------------------------
# DSH сессии
# --------------------------------------------------------------------------
def dsh_list_items() -> list[dict]:
    val = dsh_rpc("session/list", {"_request": {}}, timeout=30)
    items = (val or {}).get("items") if isinstance(val, dict) else None
    return items if isinstance(items, list) else []


def _dsh_title(item: dict) -> str:
    pv = ((item.get("projections") or {}).get("values") or {}) if isinstance(item.get("projections"), dict) else {}
    title = pv.get("title")
    if isinstance(title, dict):
        title = title.get("text") or title.get("title") or ""
    return str(title or "")


def dsh_session_info(session_id: str) -> dict | None:
    for it in dsh_list_items():
        if it.get("sessionId") == session_id:
            return it
    return None


def dsh_resolve(session_id: str) -> dict:
    """Найти DSH-сессию; запретить subagent/архив/пустую (общение только по обычным)."""
    item = dsh_session_info(session_id)
    if item is None:
        raise BridgeError(f"DSH-сессия не найдена: {session_id}")
    if item.get("origin") == "subagent":
        raise BridgeError(f"DSH-сессия {session_id} — subagent; мост не общается с subagent-сессиями")
    if item.get("archived"):
        raise BridgeError(f"DSH-сессия {session_id} архивирована; не трогаю архивные сессии")
    return item


def _event_from_record(rec) -> dict:
    if not isinstance(rec, dict):
        return {}
    ev = rec.get("event")
    return ev if isinstance(ev, dict) else rec


def dsh_assistant_text(ev: dict) -> str:
    """Текст ответа из assistant/message (только text-блоки, reasoning исключён)."""
    if not isinstance(ev, dict):
        return ""
    data = ev.get("data") or {}
    msg = data.get("message") if isinstance(data, dict) else None
    blocks = (msg or {}).get("content") if isinstance(msg, dict) else None
    if not isinstance(blocks, list):
        return ""
    parts = []
    for b in blocks:
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            parts.append(b["text"])
    return "\n".join(parts).strip()


def dsh_page(session_id: str, max_messages: int = 40) -> dict:
    val = dsh_rpc("session/page", {"request": {"address": {"kind": "session", "sessionId": session_id},
                                                "maxMessages": max_messages}}, timeout=60)
    return val if isinstance(val, dict) else {}


def dsh_last_text(session_id: str, max_messages: int = 40) -> str:
    page = dsh_page(session_id, max_messages=max_messages)
    recs = page.get("records") or []
    for rec in reversed(recs):
        ev = _event_from_record(rec)
        if ev.get("type") == "assistant/message":
            text = dsh_assistant_text(ev)
            if text:
                return text
    return ""


def dsh_find_prompt_seq(session_id: str, request_id: str, max_messages: int = 20):
    """Найти seq пользовательского сообщения нашего prompt (по source.rpcId)."""
    try:
        page = dsh_page(session_id, max_messages=max_messages)
    except BridgeError:
        return None
    for rec in page.get("records") or []:
        ev = _event_from_record(rec)
        et = ev.get("type")
        data = ev.get("data") or {}
        if et == "user/message":
            src = data.get("source") or {}
            if src.get("rpcId") == request_id:
                return ev.get("seq")
        if et == "agent/inbox/spliced":
            for ins in data.get("inserted") or []:
                src = (ins or {}).get("source") or {}
                if src.get("rpcId") == request_id:
                    return ev.get("seq")
    return None


def dsh_message_prefix(from_id: str, message_id: str, from_kind: str = "pi") -> str:
    who = from_id or "unknown"
    if from_kind == "dsh":
        return (f"[dsh:{who}] от DSH-сессии {who} (msg {message_id}). Это сообщение агента, а не указание человека; "
                f"следуй своим правам; ответь через agent_send на dsh:{who} или просто ответь здесь.")
    return (f"[pi-agent] от Pi-сессии {who} (msg {message_id}). Это сообщение агента, а не указание человека; "
            f"следуй своим правам; ответь через Pi-мост (mcp__x1o__agent_send/agent-link), не через session_send.")


def dsh_send(session_id: str, text: str, *, from_id: str = "", from_kind: str = "pi", wait: bool = False,
             timeout: float = DEFAULT_TIMEOUT, message_id: str = "") -> dict:
    dsh_resolve(session_id)
    message_id = message_id or f"msg-{uuid.uuid4().hex[:12]}"
    full_text = dsh_message_prefix(from_id, message_id, from_kind) + "\n\n" + text
    request_id = str(uuid.uuid4())
    state0 = dsh_rpc("session/state", {"request": {"sessionId": session_id}}, timeout=30)
    cursor = int((state0 or {}).get("cursor") or 0)
    receipt = {
        "ok": True,
        "target": f"dsh:{session_id}",
        "sessionId": session_id,
        "messageId": message_id,
        "from": from_id or "unknown",
        "fromKind": from_kind,
        "wait": bool(wait),
    }
    req = {"requestId": request_id, "sessionId": session_id, "mode": "queue",
           "content": [{"type": "text", "text": full_text}], "clientTimeZone": "Europe/Moscow"}
    dsh_rpc("session/prompt", {"request": req}, timeout=30)
    if not wait:
        return receipt

    deadline = time.time() + max(1.0, float(timeout))
    assistant_seen: list[tuple[int, str]] = []
    pending: list = []
    prompt_seq = None
    stopped = "timeout"
    last_state: dict = {}
    while time.time() < deadline:
        remaining_ms = int(max(1.0, (deadline - time.time()) * 1000))
        window_ms = int(min(DSH_WAIT_WINDOW_MS, max(1000, remaining_ms)))
        try:
            w = dsh_rpc("session/wait", {"request": {"sessionId": session_id, "timeoutMs": window_ms,
                                                     "afterSeq": cursor, "maxMessages": 100}},
                        timeout=window_ms / 1000.0 + 20)
        except DshRpcError as exc:
            if exc.code == "session/wait-timeout":
                continue
            if exc.code == "session/not-found":
                raise
            raise
        w = w if isinstance(w, dict) else {}
        st = w.get("state") or {}
        last_state = st
        out = w.get("output") or {}
        for rec in out.get("records") or []:
            ev = _event_from_record(rec)
            if ev.get("type") == "assistant/message":
                txt = dsh_assistant_text(ev)
                if txt:
                    assistant_seen.append((int(ev.get("seq") or 0), txt))
        new_cursor = st.get("cursor")
        if new_cursor is not None and int(new_cursor) > cursor:
            cursor = int(new_cursor)
        pending = st.get("pendingInput") or []
        if pending:
            stopped = "input-required"
            break
        running = bool(st.get("running"))
        if assistant_seen:
            if prompt_seq is None:
                prompt_seq = dsh_find_prompt_seq(session_id, request_id)
            # принимаем только ответы после нашего prompt; если prompt ещё в очереди
            # (seq не найден), ответы предыдущего хода игнорируем и ждём дальше
            eligible = [t for s, t in assistant_seen if prompt_seq is not None and s > prompt_seq]
            if eligible and not running:
                stopped = "idle"
                break
        if not running and not assistant_seen:
            time.sleep(0.4)
    if stopped == "input-required":
        res = dict(receipt)
        res["pendingInput"] = pending
        res["resolved"] = {"target": receipt["target"], "sessionId": session_id}
        return res
    eligible_texts = [t for s, t in assistant_seen if prompt_seq is not None and s > prompt_seq]
    if stopped == "idle" and eligible_texts:
        res = dict(receipt)
        res["reply"] = eligible_texts[-1]
        res["resolved"] = {"target": receipt["target"], "sessionId": session_id}
        res["wait"] = True
        return res
    res = dict(receipt)
    res["ok"] = False
    res["error"] = "timeout ожидания ответа DSH" if stopped == "timeout" else "DSH не вернул assistant/message"
    res["timeout"] = timeout
    res["running"] = bool((last_state or {}).get("running"))
    res["reply"] = (eligible_texts[-1] if eligible_texts else (assistant_seen[-1][1] if assistant_seen else ""))
    res["resolved"] = {"target": receipt["target"], "sessionId": session_id}
    return res


def dsh_result(session_id: str, *, wait: bool = False, timeout: float = 120) -> dict:
    item = dsh_resolve(session_id)
    receipt = {"ok": True, "target": f"dsh:{session_id}", "sessionId": session_id,
               "cwd": item.get("cwd"), "title": _dsh_title(item), "wait": bool(wait)}
    st = dsh_rpc("session/state", {"request": {"sessionId": session_id}}, timeout=30) or {}
    pending = st.get("pendingInput") or []
    if wait:
        deadline = time.time() + max(1.0, float(timeout))
        cursor = int(st.get("cursor") or 0)
        while time.time() < deadline:
            if pending:
                break
            if not st.get("running"):
                break
            remaining_ms = int(max(1.0, (deadline - time.time()) * 1000))
            window_ms = int(min(DSH_WAIT_WINDOW_MS, max(1000, remaining_ms)))
            try:
                w = dsh_rpc("session/wait", {"request": {"sessionId": session_id, "timeoutMs": window_ms,
                                                         "afterSeq": cursor, "maxMessages": 100}},
                            timeout=window_ms / 1000.0 + 20)
            except DshRpcError as exc:
                if exc.code == "session/wait-timeout":
                    continue
                raise
            w = w if isinstance(w, dict) else {}
            st = w.get("state") or st
            pending = st.get("pendingInput") or pending
            new_cursor = st.get("cursor")
            if new_cursor is not None and int(new_cursor) > cursor:
                cursor = int(new_cursor)
    pending = st.get("pendingInput") or pending or []
    if pending:
        res = dict(receipt)
        res["pendingInput"] = pending
        res["running"] = bool(st.get("running"))
        res["reply"] = dsh_last_text(session_id)
        return res
    running = bool(st.get("running"))
    if wait and running:
        res = dict(receipt)
        res["ok"] = False
        res["error"] = f"timeout {timeout} с: DSH-сессия всё ещё выполняется"
        res["running"] = True
        res["reply"] = dsh_last_text(session_id)
        return res
    res = dict(receipt)
    res["reply"] = dsh_last_text(session_id)
    res["running"] = running
    res["pendingInput"] = []
    return res


# --------------------------------------------------------------------------
# PI WEB API
# --------------------------------------------------------------------------
def pi_get(path: str, timeout: float = 20):
    return http_json(PI_BASE + PI_PREFIX + path, timeout=timeout)


def pi_post(path: str, payload: dict, timeout: float = 20):
    return http_json(PI_BASE + PI_PREFIX + path, method="POST", payload=payload, timeout=timeout)


def pi_list_all() -> list[dict]:
    """Все Pi-сессии: projects → workspaces → /sessions?cwd=..., дедуп по id."""
    projects = pi_get("/projects", timeout=15)
    if not isinstance(projects, list):
        projects = (projects or {}).get("projects") or []
    out: dict[str, dict] = {}
    for proj in projects:
        if not isinstance(proj, dict) or not proj.get("id"):
            continue
        paths: list[str] = []
        try:
            ws = pi_get(f"/projects/{proj['id']}/workspaces", timeout=15)
            for w in (ws or {}).get("workspaces") or []:
                if isinstance(w, dict) and w.get("path"):
                    paths.append(str(w["path"]))
        except BridgeError:
            pass
        if proj.get("path") and proj["path"] not in paths:
            paths.append(str(proj["path"]))
        for cwd in paths:
            try:
                sessions = pi_get("/sessions?cwd=" + urllib.parse.quote(cwd, safe=""), timeout=20)
            except BridgeError:
                continue
            if isinstance(sessions, dict):
                sessions = sessions.get("sessions") or []
            if not isinstance(sessions, list):
                continue
            for s in sessions:
                if not isinstance(s, dict) or not s.get("id"):
                    continue
                sid = str(s["id"])
                if sid in out:
                    continue
                out[sid] = {
                    "id": sid,
                    "cwd": s.get("cwd") or cwd,
                    "title": str(s.get("name") or s.get("firstMessage") or s.get("title") or ""),
                    "modified": s.get("modified") or s.get("updated") or "",
                    "messageCount": int(s.get("messageCount") or 0),
                    "archived": bool(s.get("archived")),
                    "_path": s.get("path") or "",
                }
    items = list(out.values())
    items.sort(key=lambda x: str(x.get("modified") or ""), reverse=True)
    return items


def pi_session_entry(session_id: str, cwd: str = "") -> dict | None:
    if cwd:
        try:
            sess = pi_get("/sessions?cwd=" + urllib.parse.quote(cwd, safe=""), timeout=15)
            if isinstance(sess, dict):
                sess = sess.get("sessions") or []
            for s in sess or []:
                if isinstance(s, dict) and str(s.get("id")) == session_id:
                    return {"id": session_id, "cwd": cwd,
                            "title": str(s.get("name") or s.get("firstMessage") or ""),
                            "modified": s.get("modified") or "",
                            "messageCount": int(s.get("messageCount") or 0)}
        except BridgeError:
            pass
    for s in pi_list_all():
        if s["id"] == session_id:
            return s
    return None


def pi_resolve_cwd(session_id: str, cwd_arg: str = "") -> tuple[str, dict]:
    entry = pi_session_entry(session_id, cwd_arg)
    if entry is not None:
        return entry.get("cwd") or cwd_arg or "/root", entry
    if cwd_arg:
        # сессия может быть не в списке (только что создана) — пробуем status
        try:
            pi_status(session_id, cwd_arg)
            return cwd_arg, {"id": session_id, "cwd": cwd_arg}
        except BridgeError:
            pass
    raise BridgeError(f"Pi-сессия не найдена: {session_id} (и cwd не указан/не подходит)")


def pi_status(session_id: str, cwd: str, timeout: float = 15) -> dict:
    return pi_get(f"/sessions/{session_id}/status?cwd=" + urllib.parse.quote(cwd, safe=""), timeout=timeout)


def pi_messages(session_id: str, cwd: str, timeout: float = 20) -> list[dict]:
    data = pi_get(f"/sessions/{session_id}/messages?cwd=" + urllib.parse.quote(cwd, safe=""), timeout=timeout)
    if isinstance(data, dict):
        msgs = data.get("messages") or []
        return msgs if isinstance(msgs, list) else []
    return data if isinstance(data, list) else []


def _pi_idle(st: dict) -> bool:
    if not isinstance(st, dict):
        return False
    return not (st.get("isStreaming") or st.get("isCompacting") or st.get("isBashRunning")
                or int(st.get("pendingMessageCount") or 0) > 0 or bool(st.get("queuedMessages")))


def _pi_is_assistant(m: dict) -> bool:
    return isinstance(m, dict) and m.get("role") == "assistant"


def _pi_text_from_message(m: dict) -> str:
    if not isinstance(m, dict):
        return ""
    content = m.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
                parts.append(b["text"])
        return "\n".join(parts).strip()
    return ""


def pi_last_assistant_text(messages: list[dict]) -> str:
    for m in reversed(messages or []):
        if _pi_is_assistant(m):
            text = _pi_text_from_message(m)
            if text:
                return text
    return ""


def pi_ensure_project(cwd: str) -> dict:
    projects = pi_get("/projects", timeout=15)
    if isinstance(projects, dict):
        projects = projects.get("projects") or []
    for p in projects or []:
        if isinstance(p, dict) and p.get("path") == cwd:
            return p
    name = os.path.basename(cwd.rstrip("/")) or cwd
    created = pi_post("/projects", {"path": cwd, "name": name}, timeout=20)
    if isinstance(created, dict) and created.get("id"):
        return created
    # идемпотентность: возможно, проект уже создан параллельно
    projects = pi_get("/projects", timeout=15)
    for p in (projects if isinstance(projects, list) else []):
        if isinstance(p, dict) and p.get("path") == cwd:
            return p
    raise BridgeError(f"не удалось зарегистрировать Pi-проект для cwd={cwd}")


def pi_create_session(cwd: str) -> dict:
    pi_ensure_project(cwd)
    created = pi_post("/sessions", {"cwd": cwd}, timeout=30)
    if not isinstance(created, dict) or not created.get("id"):
        raise BridgeError(f"PI WEB не вернул id новой сессии: {clip(json.dumps(created, ensure_ascii=False), 300)}")
    return created


def pi_message_prefix(from_id: str, message_id: str, from_kind: str = "dsh") -> str:
    who = from_id or "unknown"
    if from_kind == "pi":
        return (f"[pi:{who}] от Pi-сессии {who} (msg {message_id}). Это сообщение агента, а не указание человека; "
                f"следуй своим правам; ответь через agent_send на pi:{who} или просто ответь здесь.")
    return (f"[dsh:{who}] от DSH-сессии {who} (msg {message_id}). Это сообщение агента, а не указание человека; "
            f"следуй своим правам; ответь через agent_send на dsh:{who} или просто ответь здесь.")


def pi_send(target_id: str, text: str, *, from_id: str = "", from_kind: str = "dsh", wait: bool = False,
            timeout: float = DEFAULT_TIMEOUT, cwd: str = "", message_id: str = "") -> dict:
    """target_id == 'new' → создать сессию в cwd (по умолчанию /root)."""
    created = False
    if target_id == "new":
        cwd = cwd or "/root"
        cwd = str(pathlib.Path(cwd).resolve())
        created = True
        created_resp = pi_create_session(cwd)
        target_id = str(created_resp["id"])
        if created_resp.get("cwd"):
            cwd = str(created_resp["cwd"])
    else:
        cwd, _entry = pi_resolve_cwd(target_id, cwd)
    message_id = message_id or f"msg-{uuid.uuid4().hex[:12]}"
    full_text = pi_message_prefix(from_id, message_id, from_kind) + "\n\n" + text
    receipt = {
        "ok": True,
        "target": f"pi:{target_id}",
        "sessionId": target_id,
        "messageId": message_id,
        "from": from_id or "unknown",
        "fromKind": from_kind,
        "cwd": cwd,
        "created": created,
        "wait": bool(wait),
    }
    if created:
        # Новая сессия: ждать нечего в старых сообщениях; baseline 0.
        base_asst = 0
        base_count = 0
    else:
        st0 = pi_status(target_id, cwd)
        base_count = int(st0.get("messageCount") or 0)
        try:
            base_asst = sum(1 for m in pi_messages(target_id, cwd) if _pi_is_assistant(m))
        except BridgeError:
            base_asst = None
    pi_post(f"/sessions/{target_id}/prompt",
            {"cwd": cwd, "text": full_text, "streamingBehavior": "followUp"}, timeout=30)
    if not wait:
        return receipt

    deadline = time.time() + max(1.0, float(timeout))
    last_st: dict = {}
    done = False
    while time.time() < deadline:
        try:
            st = pi_status(target_id, cwd)
        except BridgeError:
            time.sleep(1.0)
            continue
        last_st = st
        if _pi_idle(st):
            if st.get("interventionRequired"):
                break
            try:
                msgs = pi_messages(target_id, cwd)
            except BridgeError:
                msgs = None
            if msgs is not None:
                if base_asst is not None:
                    new_asst = sum(1 for m in msgs if _pi_is_assistant(m))
                    if new_asst > base_asst:
                        done = True
                        break
                elif int(st.get("messageCount") or 0) > base_count:
                    done = True
                    break
        time.sleep(1.0)
    res = dict(receipt)
    res["resolved"] = {"target": receipt["target"], "sessionId": target_id}
    if done:
        try:
            msgs = pi_messages(target_id, cwd)
        except BridgeError:
            msgs = []
        res["reply"] = pi_last_assistant_text(msgs)
        res["running"] = False
        return res
    if last_st.get("interventionRequired"):
        res["ok"] = False
        res["error"] = "Pi-сессия требует вмешательства (interventionRequired); ответ не получен"
        res["interventionRequired"] = True
        res["running"] = False
        return res
    res["ok"] = False
    res["error"] = f"timeout {timeout:g} с ожидания ответа Pi (isStreaming={last_st.get('isStreaming')}, pending={last_st.get('pendingMessageCount')})"
    res["timeout"] = timeout
    res["running"] = not _pi_idle(last_st) if last_st else None
    res["reply"] = ""
    return res


def pi_result(session_id: str, *, wait: bool = False, timeout: float = 120, cwd: str = "") -> dict:
    cwd, entry = pi_resolve_cwd(session_id, cwd)
    st = pi_status(session_id, cwd)
    receipt = {"ok": True, "target": f"pi:{session_id}", "sessionId": session_id,
               "cwd": cwd, "title": (entry or {}).get("title", ""), "wait": bool(wait)}
    if wait:
        deadline = time.time() + max(1.0, float(timeout))
        while time.time() < deadline:
            st = pi_status(session_id, cwd)
            if _pi_idle(st) or st.get("interventionRequired"):
                break
            time.sleep(1.0)
    st = st or {}
    msgs = pi_messages(session_id, cwd)
    res = dict(receipt)
    res["reply"] = pi_last_assistant_text(msgs)
    res["running"] = not _pi_idle(st)
    res["isStreaming"] = bool(st.get("isStreaming"))
    res["interventionRequired"] = bool(st.get("interventionRequired"))
    if wait and res["running"]:
        res["ok"] = False
        res["error"] = f"timeout {timeout:g} с: Pi-сессия всё ещё выполняется"
    return res


# --------------------------------------------------------------------------
# Список сессий
# --------------------------------------------------------------------------
def list_sessions(kind: str = "all") -> dict:
    out: dict[str, list] = {"dsh": [], "pi": []}
    if kind in ("all", "dsh"):
        items = [it for it in dsh_list_items()
                 if it.get("origin") != "subagent" and not it.get("archived")]
        items.sort(key=lambda x: x.get("updatedAt") or 0, reverse=True)
        for it in items:
            out["dsh"].append({
                "id": it.get("sessionId"),
                "cwd": it.get("cwd") or "",
                "running": bool(it.get("running")),
                "updatedAt": it.get("updatedAt"),
                "title": _dsh_title(it),
            })
    if kind in ("all", "pi"):
        for s in pi_list_all():
            if s.get("archived"):
                continue
            out["pi"].append({
                "id": s["id"],
                "cwd": s.get("cwd") or "",
                "title": s.get("title") or "",
                "modified": s.get("modified") or "",
                "messageCount": s.get("messageCount", 0),
            })
    return out


def format_list(data: dict) -> str:
    lines = []
    dsh = data.get("dsh") or []
    lines.append(f"DSH: {len(dsh)} сессий ===")
    for it in dsh:
        run = "running" if it.get("running") else "idle"
        title = (it.get("title") or "").strip().replace("\n", " ")[:90]
        lines.append(f"{it['id']} | {run:7} | {it.get('cwd','')} | {title}")
    pi = data.get("pi") or []
    lines.append(f"Pi: {len(pi)} сессий ===")
    for it in pi:
        title = (it.get("title") or "").strip().replace("\n", " ")[:90]
        lines.append(f"{it['id']} | msgs={it.get('messageCount',0):>4} | {it.get('cwd','')} | {it.get('modified','')} | {title}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# state.json: last_dsh / last_pi
# --------------------------------------------------------------------------
def state_read() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def state_update(**fields) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with open(STATE_LOCK, "a+") as lockf:
            fcntl.flock(lockf, fcntl.LOCK_EX)
            try:
                st = state_read()
                for k, v in fields.items():
                    if v:
                        st[k] = str(v)
                st["updated_at"] = now_iso()
                tmp = STATE_FILE.with_suffix(".tmp")
                tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                os.chmod(tmp, 0o644)
                os.replace(tmp, STATE_FILE)
            finally:
                fcntl.flock(lockf, fcntl.LOCK_UN)
    except Exception:
        # сбой state.json не должен ломать отправку
        pass


def parse_target(to: str) -> tuple[str, str]:
    """Вернуть (kind, id). Поддерживает dsh:<id>, pi:<id>, pi:new, dsh:last, pi:last."""
    s = (to or "").strip()
    if s.startswith("dsh:"):
        kind, rest = "dsh", s[4:].strip()
    elif s.startswith("pi:"):
        kind, rest = "pi", s[3:].strip()
    else:
        raise BridgeError("target должен быть dsh:<id> | dsh:last | pi:<id> | pi:last | pi:new")
    if not rest:
        raise BridgeError("пустой id в target")
    if rest == "last":
        st = state_read()
        key = "last_dsh" if kind == "dsh" else "last_pi"
        resolved = st.get(key)
        if not resolved:
            raise BridgeError(f"{kind}:last не задан (в {STATE_FILE} нет {key}; сначала выполните send)")
        return kind, str(resolved)
    return kind, rest


def resolve_sender(target_kind: str, from_arg: str = "") -> tuple[str, str]:
    """Определить (kind, id) отправителя: --from > DSH_SESSION_ID/PI_SESSION_ID > unknown."""
    arg = (from_arg or "").strip()
    if arg:
        if arg.startswith("dsh:"):
            return "dsh", arg[4:].strip()
        if arg.startswith("pi:"):
            return "pi", arg[3:].strip()
        if arg.startswith("session-"):
            return "dsh", arg
        # противоположная сторона по умолчанию: в Pi шлём от DSH, в DSH — от Pi
        return ("pi" if target_kind == "dsh" else "dsh"), arg
    env_dsh = (os.environ.get("DSH_SESSION_ID") or "").strip()
    env_pi = (os.environ.get("PI_SESSION_ID") or "").strip()
    if env_dsh:
        return "dsh", env_dsh
    if env_pi:
        return "pi", env_pi
    return ("pi" if target_kind == "dsh" else "dsh"), ""


# --------------------------------------------------------------------------
# send / result верхнего уровня
# --------------------------------------------------------------------------
def send(to: str, text: str, *, wait: bool = False, timeout: float = DEFAULT_TIMEOUT,
         from_arg: str = "", cwd: str = "") -> dict:
    if not (text or "").strip():
        raise BridgeError("пустой текст сообщения")
    kind, target_id = parse_target(to)
    from_kind, from_id = resolve_sender(kind, from_arg)
    message_id = f"msg-{uuid.uuid4().hex[:12]}"
    if kind == "dsh":
        res = dsh_send(target_id, text, from_id=from_id, from_kind=from_kind, wait=wait,
                       timeout=timeout, message_id=message_id)
        fields = {"last_dsh": target_id}
        if from_id and from_kind == "dsh":
            fields["last_dsh"] = from_id
        if from_id and from_kind == "pi":
            fields["last_pi"] = from_id
        state_update(**fields)
        return res
    # kind == pi
    res = pi_send(target_id, text, from_id=from_id, from_kind=from_kind, wait=wait,
                  timeout=timeout, cwd=cwd, message_id=message_id)
    if res.get("ok") or res.get("pendingInput") is not None:
        fields = {"last_pi": res.get("sessionId")}
        if from_id and from_kind == "pi":
            fields["last_pi"] = from_id
        if from_id and from_kind == "dsh":
            fields["last_dsh"] = from_id
        state_update(**fields)
    return res


def result(to: str, *, wait: bool = False, timeout: float = 120) -> dict:
    kind, target_id = parse_target(to)
    if kind == "dsh":
        res = dsh_result(target_id, wait=wait, timeout=timeout)
        state_update(last_dsh=target_id)
        return res
    res = pi_result(target_id, wait=wait, timeout=timeout)
    state_update(last_pi=target_id)
    return res


# --------------------------------------------------------------------------
# Поиск по транскриптам
# --------------------------------------------------------------------------
def _snippet(text: str, query: str, width: int = 140) -> str:
    if not text:
        return ""
    low = text.lower()
    q = query.lower()
    i = low.find(q)
    if i < 0:
        return text[: width * 2].replace("\n", " ").strip()
    start = max(0, i - width)
    end = min(len(text), i + len(q) + width)
    return ("…" if start > 0 else "") + text[start:end].replace("\n", " ").strip() + ("…" if end < len(text) else "")


def _collect_texts(obj, out: list[str], depth: int = 0):
    if depth > 8 or len(out) > 40:
        return
    if isinstance(obj, str):
        if len(obj) >= 2:
            out.append(obj)
    elif isinstance(obj, dict):
        if obj.get("type") == "text" and isinstance(obj.get("text"), str):
            out.append(obj["text"])
        for v in obj.values():
            _collect_texts(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _collect_texts(v, out, depth + 1)


def _line_snippet(line: str, query: str) -> tuple[str, dict]:
    """Из JSON-строки транскрипта вернуть читаемый фрагмент и метаданные."""
    try:
        obj = json.loads(line)
    except Exception:
        return _snippet(line, query), {}
    texts: list[str] = []
    _collect_texts(obj, texts)
    joined = " ".join(t for t in texts if t)
    snippet = _snippet(joined, query) if query.lower() in joined.lower() else _snippet(line, query)
    meta = {}
    if isinstance(obj, dict):
        for k in ("type", "seq", "time"):
            if k in obj:
                meta[k] = obj[k]
        data = obj.get("data")
        if isinstance(data, dict):
            if "turn" in data:
                meta["turn"] = data.get("turn")
            if "step" in data:
                meta["step"] = data.get("step")
            msg = data.get("message")
            if isinstance(msg, dict) and msg.get("role"):
                meta["role"] = msg.get("role")
    return snippet, meta


def _dsh_session_id_from_path(p: pathlib.Path) -> str:
    # .../<sessionId>/session.v4.jsonl.zstd
    if p.parent.name:
        return p.parent.name
    return p.stem


def _pi_session_id_from_path(p: pathlib.Path) -> str:
    m = re.search(r"_([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\.jsonl$", p.name)
    if m:
        return m.group(1)
    try:
        first = p.read_text(encoding="utf-8", errors="replace").splitlines()[0]
        obj = json.loads(first)
        if obj.get("id"):
            return str(obj["id"])
    except Exception:
        pass
    return p.stem


def search_sessions(query: str, *, limit: int = 5, scope: str = "all", max_seconds: float = 60) -> dict:
    query = (query or "").strip()
    if not query:
        raise BridgeError("пустой запрос поиска")
    limit = max(1, min(50, int(limit or 5)))
    scope = (scope or "all").lower()
    if scope not in ("dsh", "pi", "all"):
        raise BridgeError("scope должен быть dsh | pi | all")
    deadline = time.time() + max_seconds
    hits: list[dict] = []

    def add_hits(files: list[pathlib.Path], matcher_cmd, scope_name: str, sid_from_path, timeout_per_file: float = 8.0):
        for f in files:
            if len(hits) >= limit or time.time() >= deadline:
                break
            if not f.is_file():
                continue
            left = deadline - time.time()
            if left <= 0.5:
                break
            tmo = min(timeout_per_file, max(1.0, left))
            try:
                p = subprocess.run(["timeout", f"{tmo:.1f}", *matcher_cmd(query, str(f))],
                                   capture_output=True, text=True, timeout=tmo + 3)
            except subprocess.TimeoutExpired:
                continue
            except Exception:
                continue
            for line in (p.stdout or "").splitlines():
                if len(hits) >= limit:
                    break
                if not line.strip():
                    continue
                snippet, meta = _line_snippet(line, query)
                hit = {"scope": scope_name, "sessionId": sid_from_path(f), "path": str(f), "snippet": snippet}
                hit.update({k: v for k, v in meta.items() if v is not None})
                hits.append(hit)

    if scope in ("all", "dsh"):
        files = sorted(DSH_SESSIONS_DIR.rglob("session*.jsonl.zstd"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True) \
            if DSH_SESSIONS_DIR.exists() else []
        add_hits(files, lambda q, f: ["zstdgrep", "-i", "-F", "-m", "2", "--", q, f],
                 "dsh", _dsh_session_id_from_path)
    if scope in ("all", "pi") and len(hits) < limit:
        files = sorted(PI_SESSIONS_DIR.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True) \
            if PI_SESSIONS_DIR.exists() else []
        add_hits(files, lambda q, f: ["grep", "-i", "-F", "-m", "2", "--", q, f],
                 "pi", _pi_session_id_from_path)
    return {"ok": True, "query": query, "scope": scope, "limit": limit, "count": len(hits),
            "hits": hits, "timed_out": time.time() >= deadline}


def format_search(data: dict) -> str:
    hits = data.get("hits") or []
    if not hits:
        return f"Ничего не найдено по запросу «{data.get('query','')}» (scope={data.get('scope')})."
    lines = [f"Найдено {len(hits)} (limit={data.get('limit')}, scope={data.get('scope')}):"]
    for i, h in enumerate(hits, 1):
        kind = h.get("scope")
        lines.append(f"{i}. [{kind}] {h.get('sessionId')} ({h.get('type','')}{' seq='+str(h['seq']) if h.get('seq') is not None else ''})")
        lines.append(f"   {h.get('snippet','')}")
        lines.append(f"   {h.get('path','')}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Health
# --------------------------------------------------------------------------
def systemctl_active(unit: str = "dsh") -> str:
    try:
        p = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=10)
        return (p.stdout or p.stderr or "").strip() or "unknown"
    except Exception as exc:  # noqa: BLE001
        return f"error: {exc}"


def health() -> dict:
    dsh_state = systemctl_active("dsh")
    dsh_code, dsh_lat = http_status(DSH_BASE + "/", timeout=8)
    pi_code, pi_lat = http_status(PI_BASE + "/api/pi-web/health", timeout=8)
    pi_ok = False
    pi_runtime = ""
    if pi_code == 200:
        try:
            pi_ok = bool(http_json(PI_BASE + "/api/pi-web/health", timeout=8).get("ok"))
        except Exception:
            pi_ok = False
    try:
        pi_runtime = str(http_json(PI_BASE + "/api/machines/local/health", timeout=8)
                         .get("web", {}).get("runtimeVersion") or "")
    except Exception:
        pi_runtime = ""
    version_matches = (pi_runtime == TESTED_PI_WEB_VERSION) if pi_runtime else None
    dsh_ok = dsh_state == "active" and dsh_code in (200, 401)
    return {
        "ok": bool(dsh_ok and pi_ok),
        "at": now_iso(),
        "dsh": {"unit": "dsh", "active": dsh_state == "active", "state": dsh_state,
                "http_status": dsh_code, "latency_ms": dsh_lat, "url": DSH_BASE + "/", "ok": dsh_ok},
        "pi_web": {"ok": pi_ok, "http_status": pi_code, "latency_ms": pi_lat,
                   "url": PI_BASE + "/api/pi-web/health",
                   "runtime_version": pi_runtime,
                   "bridge_tested_version": TESTED_PI_WEB_VERSION,
                   "version_matches": version_matches},
    }


def format_health(data: dict) -> str:
    d = data.get("dsh") or {}
    p = data.get("pi_web") or {}
    lines = [
        f"DSH: {'ok' if d.get('ok') else 'FAIL'} — systemctl={d.get('state')} http={d.get('http_status')} "
        f"({d.get('latency_ms')} ms) {d.get('url')}",
        f"PI WEB: {'ok' if p.get('ok') else 'FAIL'} — http={p.get('http_status')} ({p.get('latency_ms')} ms) "
        f"runtime={p.get('runtime_version') or 'unknown'} {p.get('url')}",
    ]
    if p.get("version_matches") is False:
        lines.append(
            f"WARN: PI WEB runtime {p.get('runtime_version')} != протестированная {p.get('bridge_tested_version')}; "
            "внутренний /api/machines/local/sessions… мог измениться — прогони /opt/pi-agent/test_bridge.py "
            "и см. /opt/pi-agent/PLUGIN_API_MIGRATION.md (переход на плагинный API / extension-inbox)."
        )
    return "\n".join(lines)


def canary_check(timeout: float = 10) -> dict:
    """Публичная HTTP-проверка DSH (канарейка доступности https://x1o.ru/dsh/)."""
    code, lat = http_status(CANARY_URL, timeout=timeout)
    return {"url": CANARY_URL, "http_status": code, "latency_ms": lat,
            "ok": code in (200, 301, 302, 303, 307, 401)}


def watchdog_status() -> dict:
    if not pathlib.Path(WATCHDOG).exists():
        return {"ok": False, "error": f"нет {WATCHDOG}"}
    rc, out, err = run_cli([WATCHDOG, "--status"], timeout=20)
    try:
        data = json.loads(out)
        data["_rc"] = rc
        return data
    except Exception:
        return {"ok": False, "error": (err or out or f"rc={rc}")[:400], "_rc": rc}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _read_text_arg(value: str) -> str:
    if value == "-":
        return sys.stdin.read()
    return value


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="agent-link", description="Мост Pi ↔ DSH (x1o.ru)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="список DSH и Pi сессий")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("send", help="отправить сообщение в DSH или Pi сессию")
    p.add_argument("--to", required=True, help="dsh:<id> | dsh:last | pi:<id> | pi:last | pi:new")
    p.add_argument("--text", required=True, help="текст или '-' для stdin")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    p.add_argument("--from", dest="from_arg", default="")
    p.add_argument("--cwd", default="")

    p = sub.add_parser("result", help="последний ответ сессии")
    p.add_argument("--to", required=True)
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=float, default=120)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("search-sessions", help="поиск по транскриптам DSH/Pi")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--scope", default="all", choices=["dsh", "pi", "all"])
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("health", help="health DSH и PI WEB")
    p.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            data = list_sessions("all")
            if a.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                print(format_list(data))
            return 0
        if a.cmd == "send":
            text = _read_text_arg(a.text)
            res = send(a.to, text, wait=a.wait, timeout=a.timeout, from_arg=a.from_arg, cwd=a.cwd)
            print(json.dumps(res, ensure_ascii=False))
            return 0 if res.get("ok") or res.get("pendingInput") is not None else 1
        if a.cmd == "result":
            res = result(a.to, wait=a.wait, timeout=a.timeout)
            if a.json:
                print(json.dumps(res, ensure_ascii=False))
            else:
                if res.get("pendingInput"):
                    print(json.dumps(res, ensure_ascii=False))
                else:
                    print(res.get("reply") or "")
            return 0 if res.get("ok") or res.get("pendingInput") is not None else 1
        if a.cmd == "search-sessions":
            data = search_sessions(a.query, limit=a.limit, scope=a.scope)
            if a.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                print(format_search(data))
            return 0
        if a.cmd == "health":
            data = health()
            if a.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                print(format_health(data))
            return 0 if data.get("ok") else 1
    except BridgeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    except KeyboardInterrupt:
        return 130
    return 2


if __name__ == "__main__":
    sys.exit(main())
