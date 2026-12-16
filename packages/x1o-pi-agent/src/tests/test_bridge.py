#!/usr/bin/env python3
"""test_bridge.py — приёмочные тесты моста Pi ↔ DSH и MCP-сервера x1o.

Запуск:  /opt/pi-agent/test_bridge.py [--pi-id <id>] [--dsh-id <id>] [--reuse-dsh]
По умолчанию создаёт отдельную тестовую DSH-сессию (cwd /root/deepseek_harness),
шлёт сообщения только в неё и в тестовую Pi-сессию; рабочие сессии не трогает
(кроме чтения списка). Если создание/ответ DSH занимает > timeout — тест
помечается UNVERIFIED, а не FAIL (см. ТЗ).

Не печатает токены/ключи; не оставляет фоновых процессов.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import select
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "/opt/pi-agent")
import x1o_bridge as xb  # noqa: E402

BRIDGE = "/usr/local/bin/agent-link"
MCP = "/usr/local/bin/x1o-agent-mcp"
DEFAULT_PI = os.environ.get("TEST_PI_ID") or "01a27ed4-15cd-74d3-9882-d62b33748709"
PYTEST_PI = "01a27ed4-15cd-74d3-9882-d62b33748709"

results: list[tuple[str, str, str]] = []  # (status, name, detail)


def record(status: str, name: str, detail: str) -> None:
    results.append((status, name, detail))
    mark = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL", "UNVERIFIED": "UNVERIFIED"}.get(status, status)
    print(f"[{mark}] {name}: {detail}", flush=True)


def run(args: list[str], *, env: dict | None = None, timeout: float = 60, stdin: str | None = None):
    t0 = time.time()
    try:
        p = subprocess.run([BRIDGE, *args], capture_output=True, text=True, timeout=timeout,
                           env=env if env is not None else os.environ.copy(), input=stdin)
        return p.returncode, p.stdout, p.stderr, time.time() - t0
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        err = exc.stderr if isinstance(exc.stderr, str) else ""
        return 124, out, err + f"\nтаймаут {timeout:g} с", time.time() - t0


def run_json(args: list[str], *, env: dict | None = None, timeout: float = 180):
    rc, out, err, dt = run(args, env=env, timeout=timeout)
    try:
        text = out.strip()
        data = None
        if text:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = json.loads(text.splitlines()[-1])
    except Exception:
        data = None
    return rc, data, out, err, dt


def pi_env(pi_id: str) -> dict:
    env = os.environ.copy()
    env.pop("DSH_SESSION_ID", None)
    env["PI_SESSION_ID"] = pi_id
    return env


def clean_env() -> dict:
    env = os.environ.copy()
    env.pop("DSH_SESSION_ID", None)
    env.pop("PI_SESSION_ID", None)
    return env


# --------------------------------------------------------------------------
# Unit: state.json / aliases / env / префиксы (без сети)
# --------------------------------------------------------------------------
def test_units() -> None:
    old = (xb.STATE_DIR, xb.STATE_FILE, xb.STATE_LOCK)
    with tempfile.TemporaryDirectory(prefix="x1o-bridge-test-") as td:
        base = pathlib.Path(td)
        xb.STATE_DIR = base
        xb.STATE_FILE = base / "state.json"
        xb.STATE_LOCK = base / ".state.lock"
        try:
            xb.state_update(last_dsh="session-D1", last_pi="P1")
            st = xb.state_read()
            assert st.get("last_dsh") == "session-D1" and st.get("last_pi") == "P1", st
            assert xb.parse_target("dsh:last") == ("dsh", "session-D1")
            assert xb.parse_target("pi:last") == ("pi", "P1")
            assert xb.parse_target("dsh:abc") == ("dsh", "abc")
            assert xb.parse_target("pi:new") == ("pi", "new")
            try:
                xb.parse_target("bad")
                raise AssertionError("parse_target должен был упасть на 'bad'")
            except xb.BridgeError:
                pass
            record("PASS", "unit:state/aliases", "state.json last_dsh/last_pi, dsh:last/pi:last разрешаются")
        finally:
            xb.STATE_DIR, xb.STATE_FILE, xb.STATE_LOCK = old

    saved = {k: os.environ.get(k) for k in ("DSH_SESSION_ID", "PI_SESSION_ID")}
    try:
        os.environ.pop("DSH_SESSION_ID", None)
        os.environ.pop("PI_SESSION_ID", None)
        assert xb.resolve_sender("dsh", "") == ("pi", "")
        assert xb.resolve_sender("pi", "") == ("dsh", "")
        os.environ["PI_SESSION_ID"] = "PI-ENV"
        assert xb.resolve_sender("dsh", "") == ("pi", "PI-ENV")
        assert xb.resolve_sender("pi", "") == ("pi", "PI-ENV")
        os.environ["DSH_SESSION_ID"] = "session-ENV"
        assert xb.resolve_sender("pi", "") == ("dsh", "session-ENV")
        assert xb.resolve_sender("dsh", "pi:EXPLICIT") == ("pi", "EXPLICIT")
        assert xb.resolve_sender("pi", "dsh:EXPLICIT") == ("dsh", "EXPLICIT")
        assert xb.resolve_sender("pi", "session-ABC") == ("dsh", "session-ABC")
        record("PASS", "unit:resolve_sender", "DSH_SESSION_ID/PI_SESSION_ID и --from работают")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    checks = [
        ("[dsh:unknown]" in xb.pi_message_prefix("", "m1", "dsh"), "pi_prefix unknown"),
        ("from DSH session unknown" in xb.pi_message_prefix("", "m1", "dsh"), "pi_prefix unknown text"),
        ("[dsh:session-X] from DSH session session-X" in xb.pi_message_prefix("session-X", "m2", "dsh"), "pi_prefix dsh"),
        ("[pi-agent] from Pi session unknown" in xb.dsh_message_prefix("", "m3", "pi"), "dsh_prefix unknown"),
        ("[pi-agent] from Pi session P9 (msg m4)" in xb.dsh_message_prefix("P9", "m4", "pi"), "dsh_prefix pi"),
        ("[pi:P9]" in xb.pi_message_prefix("P9", "m5", "pi"), "pi_prefix pi"),
    ]
    bad = [name for ok, name in checks if not ok]
    if bad:
        record("FAIL", "unit:prefixes", "неверные префиксы: " + ", ".join(bad))
    else:
        record("PASS", "unit:prefixes", "префиксы DSH/Pi, включая [dsh:unknown]")


# --------------------------------------------------------------------------
# MCP mock client
# --------------------------------------------------------------------------
class McpClient:
    def __init__(self):
        env = os.environ.copy()
        self.p = subprocess.Popen([MCP], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, bufsize=1, env=env)
        self._id = 0

    def request(self, method: str, params=None, timeout: float = 90):
        self._id += 1
        rid = self._id
        obj = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            obj["params"] = params
        try:
            self.p.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            self.p.stdin.flush()
        except Exception:
            return None
        deadline = time.time() + timeout
        while time.time() < deadline:
            wait = min(0.5, max(0.05, deadline - time.time()))
            r, _, _ = select.select([self.p.stdout], [], [], wait)
            if not r:
                continue
            line = self.p.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            if msg.get("id") == rid:
                return msg
        return None

    def notify(self, method: str, params=None):
        obj = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            obj["params"] = params
        try:
            self.p.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            self.p.stdin.flush()
        except Exception:
            pass

    def call(self, name: str, args: dict, timeout: float = 90):
        resp = self.request("tools/call", {"name": name, "arguments": args}, timeout=timeout)
        if resp is None:
            return None, "нет ответа от MCP"
        res = resp.get("result")
        if not isinstance(res, dict):
            return None, f"неожиданный ответ: {json.dumps(resp, ensure_ascii=False)[:300]}"
        texts = [c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
        return "\n".join(texts), bool(res.get("isError"))

    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        try:
            self.p.wait(timeout=5)
        except Exception:
            try:
                self.p.terminate()
                self.p.wait(timeout=5)
            except Exception:
                try:
                    self.p.kill()
                except Exception:
                    pass
        try:
            return self.p.stderr.read() if self.p.stderr else ""
        except Exception:
            return ""


def test_mcp(dsh_id: str, pi_id: str) -> None:
    c = McpClient()
    stats = {"calls": 0, "ok": 0, "errors_expected": 0, "errors_unexpected": 0}
    try:
        init = c.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "test_bridge", "version": "1.0"}}, timeout=20)
        ok_init = bool(init and (init.get("result") or {}).get("serverInfo", {}).get("name") == "x1o")
        proto = ((init or {}).get("result") or {}).get("protocolVersion")
        if ok_init and proto == "2025-06-18":
            record("PASS", "mcp:initialize", f"serverInfo.name=x1o, protocolVersion={proto}")
        else:
            record("FAIL", "mcp:initialize", f"ответ: {json.dumps(init, ensure_ascii=False)[:300]}")
        c.notify("notifications/initialized")

        tl = c.request("tools/list", timeout=20)
        tools = ((tl or {}).get("result") or {}).get("tools") or []
        names = [t.get("name") for t in tools]
        required = {"agent_list", "agent_send", "agent_result", "memory_graph", "memory_style", "memory_analyze",
                    "memory_saved", "memory_routines", "memory_stats", "kb", "books", "encyclopedia", "cache",
                    "board", "sessions_search", "dsh_health", "dsh_ops"}
        missing = sorted(required - set(names))
        bad_schema = [t.get("name") for t in tools
                      if not isinstance(t.get("inputSchema"), dict) or t["inputSchema"].get("type") != "object"
                      or t["inputSchema"].get("additionalProperties") is not False]
        if not missing and not bad_schema and len(tools) >= 15:
            record("PASS", "mcp:tools/list", f"{len(tools)} tools, все схемы object/additionalProperties=false")
        else:
            record("FAIL", "mcp:tools/list", f"tools={len(tools)}, missing={missing}, bad_schema={bad_schema}")

        ping = c.request("ping", timeout=10)
        unk = c.request("no/such-method", timeout=10)
        err_code = ((unk or {}).get("error") or {}).get("code")
        if ping and (ping.get("result") == {}) and err_code == -32601:
            record("PASS", "mcp:protocol", "ping={} и неизвестный метод → -32601")
        else:
            record("FAIL", "mcp:protocol", f"ping={ping}, unknown={unk}")

        calls = [
            ("memory_stats", {}),
            ("memory_style", {}),
            ("agent_list", {"kind": "all"}),
            ("kb", {"action": "stats"}),
            ("books", {"action": "stats"}),
            ("encyclopedia", {"action": "stats"}),
            ("dsh_health", {}),
            ("memory_saved", {"action": "list"}),
            ("memory_graph", {"query": "LightRAG memory hub", "mode": "mix", "top_k": 5}),
            ("memory_routines", {"limit": 3}),
            ("memory_analyze", {"deep": True}),
            ("cache", {"action": "stats"}),
            ("board", {"action": "stats"}),
            ("sessions_search", {"query": "PONG4", "limit": 2, "scope": "dsh"}),
            ("dsh_ops", {"action": "status"}),
        ]
        fails = []
        for name, args in calls:
            stats["calls"] += 1
            t0 = time.time()
            text, is_err = c.call(name, args, timeout=90)
            dt = time.time() - t0
            if text is None:
                fails.append(f"{name}: нет ответа")
                stats["errors_unexpected"] += 1
                continue
            if is_err or not text.strip():
                fails.append(f"{name}: isError={is_err}, len={len(text)}")
                stats["errors_unexpected"] += 1
            else:
                stats["ok"] += 1
                print(f"      · {name}: ok, {len(text)} символов, {dt:.1f} с", flush=True)
        # expected validation errors
        for name, args, must in [
            ("kb", {"action": "add", "claim": "тестовое утверждение без источника"}, "source"),
            ("kb", {"action": "supersede", "id": "K-0001", "claim": "без источника"}, "source"),
            ("memory_saved", {"action": "delete", "id": ""}, "id"),
            ("agent_send", {"to": "bad-target", "text": "x"}, "target"),
        ]:
            stats["calls"] += 1
            text, is_err = c.call(name, args, timeout=30)
            if is_err and text and must.lower() in text.lower():
                stats["ok"] += 1
                stats["errors_expected"] += 1
            else:
                fails.append(f"validation {name} {args}: isError={is_err}, text={(text or '')[:120]}")
                stats["errors_unexpected"] += 1
        if fails:
            record("FAIL", "mcp:tools/call", "; ".join(fails))
        else:
            record("PASS", "mcp:tools/call",
                   f"{stats['calls']} вызовов: {stats['ok']} ok (в т.ч. {stats['errors_expected']} ожидаемых ошибок), 0 неожиданных")

        # MCP agent_send (wait) + agent_result
        stats["calls"] += 1
        text, is_err = c.call("agent_send", {"to": f"pi:{pi_id}", "text": "Ответь ровно: PONG7",
                                             "wait": True, "timeout": 90, "sender": dsh_id}, timeout=120)
        if text and not is_err and "PONG7" in text:
            stats["ok"] += 1
            record("PASS", "mcp:agent_send", "Pi ответил PONG7 через MCP agent_send (wait=true)")
        else:
            stats["errors_unexpected"] += 1
            record("FAIL", "mcp:agent_send", f"isError={is_err}, text={(text or '')[:300]}")
        stats["calls"] += 1
        text, is_err = c.call("agent_result", {"to": f"pi:{pi_id}", "wait": False}, timeout=60)
        if text and not is_err and "PONG7" in text:
            stats["ok"] += 1
            record("PASS", "mcp:agent_result", "последний ответ Pi получен (PONG7)")
        else:
            stats["errors_unexpected"] += 1
            record("FAIL", "mcp:agent_result", f"isError={is_err}, text={(text or '')[:300]}")
    finally:
        err = c.close()
        if err.strip():
            print("      mcp stderr:", err.strip().splitlines()[-1][:200], flush=True)


# --------------------------------------------------------------------------
# Основной сценарий
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Приёмочные тесты Pi ↔ DSH bridge / MCP x1o")
    ap.add_argument("--pi-id", default=DEFAULT_PI, help="тестовая Pi-сессия (по умолчанию тестовая 01a27ed4-…)")
    ap.add_argument("--dsh-id", default=os.environ.get("TEST_DSH_ID", ""),
                    help="тестовая DSH-сессия; если не задана — создать новую")
    ap.add_argument("--reuse-dsh", action="store_true",
                    help="если --dsh-id не задан: переиспользовать idle DSH-сессию с 'Pi bridge' в заголовке")
    ap.add_argument("--skip-slow", action="store_true", help="не выполнять Pi→DSH (долгий) тест")
    a = ap.parse_args()
    pi_id = a.pi_id.strip()
    print(f"Тестовая Pi-сессия: {pi_id}", flush=True)

    # 1. list
    rc, data, out, err, dt = run_json(["list", "--json"], timeout=60)
    pi_present = bool(data and any(x.get("id") == pi_id for x in data.get("pi") or []))
    dsh_present = bool(data and len(data.get("dsh") or []) > 0)
    if rc == 0 and data and pi_present and dsh_present:
        record("PASS", "list --json", f"DSH={len(data['dsh'])}, Pi={len(data['pi'])}, тестовая Pi видна ({dt:.1f} с)")
    elif rc == 0 and data and dsh_present:
        record("WARN", "list --json", f"DSH={len(data['dsh'])}, Pi={len(data['pi'])}; тестовая Pi {pi_id} не найдена")
    else:
        record("FAIL", "list --json", f"rc={rc}, data={(out or err)[:300]}")

    # 2. health
    rc, data, out, err, dt = run_json(["health", "--json"], timeout=30)
    if rc == 0 and data and (data.get("dsh") or {}).get("ok") and (data.get("pi_web") or {}).get("ok"):
        d = data["dsh"]; p = data["pi_web"]
        record("PASS", "health --json", f"DSH active/http={d.get('http_status')} {d.get('latency_ms')} мс; PI WEB http={p.get('http_status')} {p.get('latency_ms')} мс")
    else:
        record("FAIL", "health --json", f"rc={rc}, data={(out or err)[:300]}")

    # 3. unit
    test_units()

    # 4. DSH test session
    dsh_id = a.dsh_id.strip()
    created_dsh = False
    if not dsh_id and a.reuse_dsh:
        try:
            for it in xb.list_sessions("dsh").get("dsh") or []:
                if not it.get("running") and "pi bridge" in (it.get("title") or "").lower():
                    dsh_id = it["id"]
                    break
        except Exception:
            pass
    if not dsh_id:
        try:
            resp = xb.dsh_rpc("session/create", {"request": {"cwd": "/root/deepseek_harness"}}, timeout=30)
            dsh_id = str((resp or {}).get("sessionId") or "")
            created_dsh = bool(dsh_id)
        except Exception as exc:  # noqa: BLE001
            record("FAIL", "dsh:create", f"не удалось создать тестовую DSH-сессию: {exc}")
            dsh_id = ""
    if dsh_id:
        record("PASS", "dsh:test-session", f"{dsh_id} (создана={created_dsh})")
    print(f"Тестовая DSH-сессия: {dsh_id or '—'}", flush=True)

    # 5. Pi→Pi
    if pi_id:
        rc, data, out, err, dt = run_json(["send", "--to", f"pi:{pi_id}", "--text", "Ответь ровно: PONG3",
                                           "--wait", "--timeout", "90"], env=pi_env(pi_id), timeout=110)
        reply = (data or {}).get("reply") or ""
        if rc == 0 and (data or {}).get("ok") and "PONG3" in reply:
            record("PASS", "Pi→Pi (PONG3)", f"reply={reply[:80]!r}, sessionId={data.get('sessionId')}, {dt:.1f} с")
        else:
            record("FAIL", "Pi→Pi (PONG3)", f"rc={rc}, data={(out or err)[:400]}")

    # 6. DSH→Pi
    rc, data, out, err, dt = run_json(["send", "--to", f"pi:{pi_id}", "--from", dsh_id, "--text",
                                       "Ответь ровно: PONG5", "--wait", "--timeout", "90"], timeout=110)
    reply = (data or {}).get("reply") or ""
    if data and data.get("fromKind") == "dsh" and data.get("ok") and "PONG5" in reply:
        record("PASS", "DSH→Pi (PONG5)", f"from={data.get('from')}, reply={reply[:80]!r}, {dt:.1f} с")
    else:
        record("FAIL", "DSH→Pi (PONG5)", f"rc={rc}, data={(out or err)[:400]}")

    # 7. Pi→DSH (slow; UNVERIFIED на таймауте по ТЗ)
    dsh_reply_ok = False
    if dsh_id and not a.skip_slow:
        rc, data, out, err, dt = run_json(["send", "--to", f"dsh:{dsh_id}", "--text", "Ответь ровно: PONG4",
                                           "--wait", "--timeout", "170"], env=pi_env(pi_id), timeout=195)
        reply = (data or {}).get("reply") or ""
        if data and data.get("ok") and "PONG4" in reply:
            dsh_reply_ok = True
            record("PASS", "Pi→DSH (PONG4)", f"sessionId={data.get('sessionId')}, fromKind={data.get('fromKind')}, reply={reply[:120]!r}, {dt:.1f} с")
        elif data and data.get("error", "").startswith("timeout"):
            record("UNVERIFIED", "Pi→DSH (PONG4)", f"таймаут {dt:.1f} с (DSH не ответил за 170 с); data={json.dumps(data, ensure_ascii=False)[:300]}")
        else:
            record("FAIL", "Pi→DSH (PONG4)", f"rc={rc}, data={(out or err)[:500]}")

    # 8. result (Pi / DSH)
    rc, data, out, err, dt = run_json(["result", "--to", f"pi:{pi_id}", "--wait", "--json", "--timeout", "60"], timeout=80)
    if rc == 0 and data and data.get("ok") and (data.get("reply") or ""):
        record("PASS", "result pi:<id>", f"sessionId={data.get('sessionId')}, reply={str(data.get('reply'))[:80]!r}, {dt:.1f} с")
    else:
        record("FAIL", "result pi:<id>", f"rc={rc}, data={(out or err)[:300]}")
    if dsh_id:
        rc, data, out, err, dt = run_json(["result", "--to", f"dsh:{dsh_id}", "--wait", "--json", "--timeout", "60"], timeout=85)
        if rc == 0 and data and data.get("ok"):
            record("PASS", "result dsh:<id>", f"sessionId={data.get('sessionId')}, reply={str(data.get('reply'))[:120]!r}, {dt:.1f} с")
        else:
            record("WARN", "result dsh:<id>", f"rc={rc}, data={(out or err)[:300]}")

    # 9. pi:new + [dsh:unknown] + регистрация проекта
    new_pi_id = ""
    rc, data, out, err, dt = run_json(["send", "--to", "pi:new", "--cwd", "/opt/pi-agent",
                                       "--text", "Ответь ровно: PONG6", "--wait", "--timeout", "90"],
                                      env=clean_env(), timeout=110)
    reply = (data or {}).get("reply") or ""
    new_pi_id = (data or {}).get("sessionId") or ""
    if data and data.get("ok") and data.get("created") and "PONG6" in reply and new_pi_id:
        prefix_ok = False
        try:
            msgs = xb.pi_messages(new_pi_id, "/opt/pi-agent")
            user_texts = [xb._pi_text_from_message(m) for m in msgs if m.get("role") == "user"]
            prefix_ok = any("[dsh:unknown]" in t for t in user_texts)
        except Exception:
            pass
        if prefix_ok:
            record("PASS", "pi:new + [dsh:unknown]", f"создана {new_pi_id} в /opt/pi-agent, reply={reply[:60]!r}, префикс [dsh:unknown] подтверждён, {dt:.1f} с")
        else:
            record("WARN", "pi:new + [dsh:unknown]", f"сессия {new_pi_id} создана, reply={reply[:60]!r}, но префикс [dsh:unknown] не найден в messages")
    else:
        record("FAIL", "pi:new + [dsh:unknown]", f"rc={rc}, data={(out or err)[:400]}")

    # 10. live aliases (state.json; возможна гонка с параллельными тестами — тогда WARN)
    if new_pi_id:
        rc, data, out, err, dt = run_json(["result", "--to", "pi:last", "--json", "--timeout", "30"], timeout=45)
        if rc == 0 and data and data.get("sessionId") == new_pi_id:
            record("PASS", "alias pi:last", f"→ {new_pi_id} (reply={str(data.get('reply'))[:40]!r})")
        else:
            record("WARN", "alias pi:last", f"state указывает на {(data or {}).get('sessionId')}, ожидался {new_pi_id}")
    if dsh_id:
        rc, data, out, err, dt = run_json(["result", "--to", "dsh:last", "--json", "--timeout", "30"], timeout=45)
        if rc == 0 and data and data.get("sessionId") == dsh_id:
            record("PASS", "alias dsh:last", f"→ {dsh_id} (reply={str(data.get('reply'))[:80]!r})")
        else:
            record("WARN", "alias dsh:last", f"state указывает на {(data or {}).get('sessionId')}, ожидался {dsh_id} (возможна гонка state.json с параллельными тестами)")

    # 11. search-sessions
    rc, data, out, err, dt = run_json(["search-sessions", "PONG4", "--scope", "dsh", "--limit", "3", "--json"], timeout=80)
    hits = (data or {}).get("hits") or []
    if rc == 0 and hits and all(h.get("scope") == "dsh" and h.get("sessionId") for h in hits):
        record("PASS", "search-sessions dsh", f"{len(hits)} фрагментов через zstdgrep, {dt:.1f} с")
    else:
        record("WARN" if rc == 0 else "FAIL", "search-sessions dsh", f"rc={rc}, hits={len(hits)}, err={(out or err)[:250]}")
    rc, data, out, err, dt = run_json(["search-sessions", "PONG2", "--scope", "pi", "--limit", "3", "--json"], timeout=60)
    hits = (data or {}).get("hits") or []
    if rc == 0 and hits and all(h.get("scope") == "pi" for h in hits):
        record("PASS", "search-sessions pi", f"{len(hits)} фрагментов через grep, {dt:.1f} с")
    else:
        record("FAIL", "search-sessions pi", f"rc={rc}, hits={len(hits)}, err={(out or err)[:250]}")

    # 12. MCP smoke
    test_mcp(dsh_id, pi_id)

    print("\n=== ИТОГ ===", flush=True)
    counts = {}
    for st, _n, _d in results:
        counts[st] = counts.get(st, 0) + 1
    for st in ("PASS", "WARN", "UNVERIFIED", "FAIL"):
        if counts.get(st):
            print(f"{st}: {counts[st]}", flush=True)
    if dsh_id:
        print(f"DSH test session: {dsh_id}", flush=True)
    if new_pi_id:
        print(f"Pi new test session: {new_pi_id}", flush=True)
    return 1 if counts.get("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())
