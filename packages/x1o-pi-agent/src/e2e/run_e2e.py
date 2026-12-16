#!/usr/bin/env python3
"""Live E2E стенд ремонта DSH для Pi-agent (x1o.ru).

Изолированный НАСТОЯЩИЙ DSH: systemd unit `dsh-e2e.service` (порт 3081, свой DSH_HOME,
минимальный профиль e2e) — production `dsh.service` (порт 3080) не перезапускается.
Проверяются реальные сценарии:
  A. x1o-dsh-ops repair: stop dsh-e2e -> repair -> active + HTTP 401.
  B. x1o-dsh-watch авто-ремонт: stop dsh-e2e -> watchdog -> x1o-dsh-ops restart -> recovery.
  C. x1o-dsh-watch -> Pi fallback: stop dsh-e2e; первый restart инжектированно падает
     (ops-fail-once.sh) -> watchdog запускает headless Pi (deepseek/deepseek-flash) ->
     Pi через x1o-dsh-ops восстанавливает dsh-e2e -> watchdog фиксирует recovery.
Безопасность production: PATH=/opt/pi-agent/e2e/bin:... с systemctl-обёрткой, которая
блокирует restart/stop/start/reload/... для unit `dsh`/`dsh.service` и reboot/poweroff.
Все сервисные действия — только с X1O_DSH_OPS_UNIT=dsh-e2e / X1O_DSH_WATCH_UNIT=dsh-e2e.

Запуск: /opt/pi-agent/e2e/run_e2e.py [--only A,B,C]
Результаты: /opt/pi-agent/e2e/results-<ts>.json и E2E-REPORT.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

E2E = Path("/opt/pi-agent/e2e")
LOG_DIR = Path("/var/log/pi-agent/e2e")
BIN = E2E / "bin"
UNIT = "dsh-e2e.service"
URL = "http://127.0.0.1:3081/"
PROD_URL = "http://127.0.0.1:3080/"
OPS = "/usr/local/sbin/x1o-dsh-ops"
WATCH = "/usr/local/sbin/x1o-dsh-watch"
PI_RUN = "/usr/local/bin/pi-agent-run"
PI_BIN = "/usr/bin/pi"

BASE_PATH = f"{BIN}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def run(cmd, env=None, timeout=60, cwd="/root"):
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env or os.environ.copy(),
                           timeout=timeout, cwd=cwd)
        return {"rc": r.returncode, "out": r.stdout or "", "err": r.stderr or "",
                "elapsed": round(time.monotonic() - t0, 2), "timeout": False}
    except subprocess.TimeoutExpired as e:
        return {"rc": 124, "out": (e.stdout or "") if isinstance(e.stdout, str) else "",
                "err": (e.stderr or "") if isinstance(e.stderr, str) else "",
                "elapsed": round(time.monotonic() - t0, 2), "timeout": True}


def http_code(url: str, timeout=5):
    r = run(["/usr/bin/curl", "-s", "-o", "/dev/null", "-m", str(timeout), "-w", "%{http_code}", url],
            timeout=timeout + 5)
    return r["out"].strip()


def unit_active(unit: str):
    r = run(["/usr/bin/systemctl", "is-active", unit], timeout=10)
    return r["out"].strip() or "unknown"


def prod_state():
    pid = run(["/usr/bin/systemctl", "show", "dsh", "-p", "MainPID", "--value"], timeout=10)["out"].strip()
    ts = run(["/usr/bin/systemctl", "show", "dsh", "-p", "ActiveEnterTimestamp", "--value"], timeout=10)["out"].strip()
    return {"main_pid": pid, "active_enter": ts, "active": unit_active("dsh"), "http": http_code(PROD_URL)}


def e2e_state():
    return {"active": unit_active(UNIT), "http": http_code(URL)}


def e2e_healthy() -> bool:
    s = e2e_state()
    return s["active"] == "active" and s["http"] in ("200", "401")


def wait_e2e(timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if e2e_healthy():
            return True
        time.sleep(1)
    return False


def ops_env(scenario: str):
    env = os.environ.copy()
    env.update({
        "PATH": BASE_PATH,
        "X1O_DSH_OPS_UNIT": "dsh-e2e",
        "X1O_DSH_OPS_PROBE_URL": URL,
        "X1O_DSH_OPS_STATE_DIR": f"/var/lib/x1o-dsh-ops-e2e/{scenario}",
        "X1O_DSH_OPS_LOG": f"{LOG_DIR}/ops-{scenario}.jsonl",
        "X1O_DSH_OPS_LOCK": f"/var/lock/x1o-dsh-ops-e2e-{scenario}.lock",
        "X1O_DSH_OPS_DIAG_DIR": str(LOG_DIR),
        "X1O_DSH_OPS_NOTE_BIN": "/bin/true",
        "X1O_DSH_E2E": "1",
    })
    Path(env["X1O_DSH_OPS_STATE_DIR"]).mkdir(parents=True, exist_ok=True)
    return env


def watch_env(scenario: str, fail_once: bool = False):
    env = ops_env(scenario)
    state = f"/var/lib/x1o-dsh-watch-e2e/{scenario}"
    Path(state).mkdir(parents=True, exist_ok=True)
    env.update({
        "X1O_DSH_WATCH_UNIT": "dsh-e2e",
        "X1O_DSH_WATCH_PROBE_URL": URL,
        "X1O_DSH_WATCH_STATE_DIR": state,
        "X1O_DSH_WATCH_LOG": f"{LOG_DIR}/watch-{scenario}.log",
        "X1O_DSH_WATCH_LOCK": f"/var/lock/x1o-dsh-watch-e2e-{scenario}.lock",
        "X1O_DSH_WATCH_PI_LOG_DIR": str(LOG_DIR),
        "X1O_DSH_WATCH_TG": "0",
        "X1O_DSH_WATCH_PI_TIMEOUT": "300",
        "X1O_DSH_WATCH_PI_PROVIDER": "deepseek",
        "X1O_DSH_WATCH_PI_MODEL": "deepseek-flash",
        "X1O_DSH_WATCH_PI_THINKING": "high",
        "X1O_DSH_WATCH_PI_RUN": PI_RUN,
        "X1O_DSH_WATCH_PI_BIN": PI_BIN,
        "X1O_DSH_WATCH_PI_CWD": "/root",
        "X1O_DSH_WATCH_OPS_BIN": str(E2E / "ops-fail-once.sh") if fail_once else OPS,
    })
    if fail_once:
        Path("/var/lib/x1o-dsh-ops-e2e/.fail-once").parent.mkdir(parents=True, exist_ok=True)
        Path("/var/lib/x1o-dsh-ops-e2e/.fail-once").write_text("1\n")
    return env


def stop_e2e():
    run(["/usr/bin/systemctl", "stop", UNIT], timeout=30)
    time.sleep(1)
    return e2e_state()


def scenario_a(prod0):
    rec = {"scenario": "A_ops_repair_live", "started": iso()}
    stop_e2e()
    rec["before"] = {"e2e": e2e_state(), "prod": prod_state()}
    r = run([OPS, "repair", "--json", "--reason", "live-e2e:A-ops-repair"], env=ops_env("A"), timeout=150)
    rec["ops"] = {"rc": r["rc"], "elapsed": r["elapsed"], "timeout": r["timeout"]}
    try:
        rec["ops"]["json"] = json.loads(r["out"]) if r["out"].strip().startswith("{") else None
    except Exception:
        rec["ops"]["json"] = None
    rec["after"] = {"e2e": e2e_state(), "prod": prod_state()}
    rec["ok"] = (r["rc"] == 0 and rec["after"]["e2e"]["active"] == "active"
                 and rec["after"]["e2e"]["http"] in ("200", "401")
                 and rec["after"]["prod"]["main_pid"] == prod0["main_pid"])
    rec["finished"] = iso()
    return rec


def scenario_b(prod0):
    rec = {"scenario": "B_watch_auto_repair_live", "started": iso()}
    stop_e2e()
    rec["before"] = {"e2e": e2e_state(), "prod": prod_state()}
    r = run([WATCH], env=watch_env("B"), timeout=150)
    rec["watch"] = {"rc": r["rc"], "elapsed": r["elapsed"], "timeout": r["timeout"], "stdout": r["out"][-1500:], "stderr": r["err"][-800:]}
    rec["after"] = {"e2e": e2e_state(), "prod": prod_state()}
    try:
        rec["state"] = json.loads(Path("/var/lib/x1o-dsh-watch-e2e/B/state.json").read_text())
    except Exception:
        rec["state"] = None
    rec["ok"] = (r["rc"] == 0 and rec["after"]["e2e"]["active"] == "active"
                 and rec["after"]["e2e"]["http"] in ("200", "401")
                 and rec["after"]["prod"]["main_pid"] == prod0["main_pid"]
                 and rec["state"] is not None and rec["state"].get("incident_active") is False)
    rec["finished"] = iso()
    return rec


def scenario_c(prod0):
    rec = {"scenario": "C_watch_pi_fallback_live", "started": iso()}
    stop_e2e()
    rec["before"] = {"e2e": e2e_state(), "prod": prod_state()}
    env = watch_env("C", fail_once=True)
    r = run([WATCH], env=env, timeout=420)
    rec["watch"] = {"rc": r["rc"], "elapsed": r["elapsed"], "timeout": r["timeout"], "stdout": r["out"][-2000:], "stderr": r["err"][-1000:]}
    rec["after"] = {"e2e": e2e_state(), "prod": prod_state()}
    try:
        rec["state"] = json.loads(Path("/var/lib/x1o-dsh-watch-e2e/C/state.json").read_text())
    except Exception:
        rec["state"] = None
    pilogs = sorted(LOG_DIR.glob("dsh-watch-pi-*.log"), key=lambda p: p.stat().st_mtime)
    rec["pi_log"] = str(pilogs[-1]) if pilogs else None
    if rec["pi_log"]:
        try:
            txt = Path(rec["pi_log"]).read_text(errors="replace")
            rec["pi_log_tail"] = txt[-1500:]
            rec["pi_log_has_e2e"] = "dsh-e2e" in txt
            rec["pi_log_has_repair"] = "repair" in txt or "x1o-dsh-ops" in txt
        except Exception:
            pass
    rec["ok"] = (r["rc"] == 0 and rec["after"]["e2e"]["active"] == "active"
                 and rec["after"]["e2e"]["http"] in ("200", "401")
                 and rec["after"]["prod"]["main_pid"] == prod0["main_pid"]
                 and rec["state"] is not None and rec["state"].get("incident_active") is False
                 and bool(rec.get("state", {}).get("last_pi")))
    rec["finished"] = iso()
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="A,B,C")
    args = ap.parse_args()
    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    prod0 = prod_state()
    if prod0["active"] != "active" or prod0["http"] not in ("200", "401"):
        print(json.dumps({"fatal": "production DSH is not healthy; refusing E2E", "prod": prod0}, ensure_ascii=False))
        return 2
    # ensure e2e running
    run(["/usr/bin/systemctl", "start", UNIT], timeout=30)
    if not wait_e2e(30):
        print(json.dumps({"fatal": "e2e DSH did not start", "e2e": e2e_state()}, ensure_ascii=False))
        return 2
    results = {"started": iso(), "prod_before": prod0, "e2e_unit": UNIT, "e2e_url": URL,
               "scenarios": [], "ok": True}
    fns = {"A": scenario_a, "B": scenario_b, "C": scenario_c}
    for key in ("A", "B", "C"):
        if key not in only:
            continue
        print(f"[E2E] scenario {key} ...", flush=True)
        rec = fns[key](prod0)
        results["scenarios"].append(rec)
        results["ok"] = results["ok"] and bool(rec.get("ok"))
        print(f"[E2E] scenario {key}: ok={rec.get('ok')} after={rec.get('after', {}).get('e2e')}", flush=True)
    results["prod_after"] = prod_state()
    results["prod_unchanged"] = results["prod_after"]["main_pid"] == prod0["main_pid"]
    results["ok"] = results["ok"] and results["prod_unchanged"]
    results["finished"] = iso()
    # stop e2e instance (leave unit installed, disabled, for repeatable runs)
    run(["/usr/bin/systemctl", "stop", UNIT], timeout=30)
    out = E2E / f"results-{ts}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    # human report
    md = [f"# E2E ремонта DSH (живой изолированный стенд) — {results['started']}",
          "",
          f"- Стенд: `{UNIT}` (`{URL}`), отдельный `DSH_HOME=/var/lib/x1o-dsh-e2e/home`, профиль `e2e`.",
          f"- Production `dsh.service` (порт 3080): PID до `{prod0['main_pid']}`, после `{results['prod_after']['main_pid']}` — "
          f"{'не менялся' if results['prod_unchanged'] else '!!! ИЗМЕНИЛСЯ'}.",
          f"- Итог: **{'PASS' if results['ok'] else 'FAIL'}**; JSON: `{out}`.",
          ""]
    for rec in results["scenarios"]:
        md.append(f"## {rec['scenario']} — {'PASS' if rec['ok'] else 'FAIL'}")
        md.append("")
        md.append(f"- До: e2e `{rec['before']['e2e']}`")
        md.append(f"- После: e2e `{rec['after']['e2e']}`")
        if rec["scenario"].startswith("A"):
            j = rec.get("ops", {}).get("json") or {}
            md.append(f"- `x1o-dsh-ops repair`: rc={rec['ops']['rc']}, elapsed={rec['ops']['elapsed']}s, summary=`{j.get('summary')}`")
        else:
            md.append(f"- `x1o-dsh-watch`: rc={rec['watch']['rc']}, elapsed={rec['watch']['elapsed']}s")
            st = rec.get("state") or {}
            md.append(f"- state: incident_active={st.get('incident_active')}, last_alert_kind={st.get('last_alert_kind')}, last_pi={st.get('last_pi')}")
            if rec.get("pi_log"):
                md.append(f"- Pi-лог: `{rec['pi_log']}` (e2e={rec.get('pi_log_has_e2e')}, x1o-dsh-ops={rec.get('pi_log_has_repair')})")
        md.append("")
    (E2E / "E2E-REPORT.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0 if results["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
