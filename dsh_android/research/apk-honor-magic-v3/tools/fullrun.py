#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полный прогон самообучения APK-темы с мониторингом CPU/RAM и блокировкой очереди.

  python3 tools/fullrun.py --label 2026-12-15-trial --limit-standards 20 --max-docs 8 --links-per-doc 4

Очередь: x1o-study-lock acquire <session> --ttl 180 --step "..." (код 3 — занято/нагрузка:
не запускаем, выходим с кодом 3) → шаги → release в finally (даже при ошибке).
"""
import argparse, datetime as dt, json, os, pathlib, subprocess, sys, threading, time
BASE = pathlib.Path(__file__).resolve().parent.parent
TOOLS = BASE / "tools"
SESSION = "session-94e0a739-7d1f-43dd-a365-921314369207"

def meminfo():
    d = {}
    for line in open("/proc/meminfo", encoding="utf-8"):
        k, v = line.split(":", 1); d[k] = int(v.strip().split()[0])
    return (d["MemTotal"] - d["MemAvailable"]) / 1024, d["MemAvailable"] / 1024, (d["SwapTotal"] - d["SwapFree"]) / 1024

def cpu_stat():
    v = [int(x) for x in open("/proc/stat").readline().split()[1:]]
    return sum(v), v[3] + (v[4] if len(v) > 4 else 0)

class Monitor(threading.Thread):
    def __init__(self, out, interval=5):
        super().__init__(daemon=True); self.out = out; self.interval = interval; self.stop = False
    def run(self):
        prev = cpu_stat(); prev_t = time.time()
        while not self.stop:
            time.sleep(self.interval)
            cur = cpu_stat(); now = time.time()
            tot = cur[0] - prev[0]; idle = cur[1] - prev[1]
            cpu = (1 - idle / tot) * 100 if tot else 0.0
            prev = cur; used, avail, swap = meminfo()
            try: l1 = float(open("/proc/loadavg").read().split()[0])
            except Exception: l1 = 0.0
            rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "load1": round(l1,2),
                   "cpu_pct": round(cpu,1), "mem_used_mb": round(used), "mem_avail_mb": round(avail), "swap_mb": round(swap)}
            with self.out.open("a", encoding="utf-8") as f: f.write(json.dumps(rec)+"\n")

def lock(cmd, *args):
    try:
        p = subprocess.run(["x1o-study-lock", cmd, *args], capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout + p.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return 99, f"{type(e).__name__}: {e}"

def run_step(name, args, logdir, steps, timeout=3600):
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, *args], cwd=str(BASE), capture_output=True, text=True, timeout=timeout)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = 124, "", f"timeout {timeout}s"
    sec = round(time.time() - t0, 1)
    (logdir / f"{name}.out").write_text(out[-20000:], encoding="utf-8")
    (logdir / f"{name}.err").write_text(err[-20000:], encoding="utf-8")
    steps.append({"step": name, "rc": rc, "sec": sec, "stderr_tail": err[-800:], "stdout_tail": out[-1200:]})
    print(f"[{name}] rc={rc} {sec}с")
    return rc, out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default=dt.date.today().isoformat() + "-run")
    ap.add_argument("--limit-standards", type=int, default=0)
    ap.add_argument("--max-docs", type=int, default=5)
    ap.add_argument("--links-per-doc", type=int, default=3)
    ap.add_argument("--skip-lock", action="store_true")
    a = ap.parse_args()
    run_dir = BASE / "runs" / a.label; run_dir.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    if not a.skip_lock:
        rc, msg = lock("acquire", SESSION, "--ttl", "180", "--step", f"самообучение {a.label}")
        (run_dir / "lock.txt").write_text(f"acquire rc={rc}\n{msg}\n", encoding="utf-8")
        print("lock acquire:", rc, msg.replace("\n", " | ")[:200])
        if rc == 3:
            print("ЗАНЯТО/НАГРУЗКА — прогон отложен (повторить через 10–15 минут)")
            return 3
        if rc != 0:
            print("lock: неожиданный код", rc)
    mon = Monitor(run_dir / "monitor.jsonl"); mon.start()
    steps = []
    try:
        collect_args = [str(TOOLS / "collect.py")]
        if a.limit_standards: collect_args += ["--limit", str(a.limit_standards)]
        else: collect_args += ["--all"]
        run_step("collect", collect_args, run_dir, steps)
        run_step("vendors", [str(TOOLS / "vendor_collect.py"), "--links-per-vendor", str(a.links_per_doc)], run_dir, steps)
        run_step("dedupe", [str(TOOLS / "dedupe.py")], run_dir, steps)
        run_step("index", [str(TOOLS / "litdb.py"), "index"], run_dir, steps)
        run_step("deepread", [str(TOOLS / "deepread.py"), "--max-docs", str(a.max_docs),
                              "--links-per-doc", str(a.links_per_doc), "--depth", "1"], run_dir, steps)
        run_step("dedupe2", [str(TOOLS / "dedupe.py")], run_dir, steps)
        run_step("index2", [str(TOOLS / "litdb.py"), "index"], run_dir, steps)
        run_step("topics", [str(TOOLS / "topics.py")], run_dir, steps)
        run_step("bench", [str(TOOLS / "bench.py"), "--k", "5"], run_dir, steps)
        run_step("report", [str(TOOLS / "report.py")], run_dir, steps)
    finally:
        mon.stop = True; mon.join(timeout=10)
        if not a.skip_lock:
            rc, msg = lock("release", SESSION)
            (run_dir / "release.txt").write_text(f"release rc={rc}\n{msg}\n", encoding="utf-8")
            print("lock release:", rc, msg.replace("\n", " | ")[:160])
    # сводка
    samples = []
    mp = run_dir / "monitor.jsonl"
    if mp.exists():
        for ln in mp.read_text(encoding="utf-8").splitlines():
            try: samples.append(json.loads(ln))
            except Exception: pass
    summary = {"label": a.label, "finished": dt.datetime.now().isoformat(timespec="seconds"),
               "steps": steps,
               "samples": len(samples),
               "load1_max": max((s["load1"] for s in samples), default=None),
               "cpu_max": max((s["cpu_pct"] for s in samples), default=None),
               "mem_avail_min": min((s["mem_avail_mb"] for s in samples), default=None),
               "errors": [s for s in steps if s["rc"] != 0]}
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("label","samples","load1_max","cpu_max","mem_avail_min")}, ensure_ascii=False))
    print("ошибок в шагах:", len(summary["errors"]))
    return 0 if not summary["errors"] else 1

if __name__ == "__main__":
    sys.exit(main())
