#!/usr/bin/env python3
"""One queue for the heavy jobs (whisper, noise scan, motion render, ffmpeg render): one at a time.

Replaces shell loops such as `while tasklist | grep -qi ffmpeg; do sleep 15; done`, which start a
new process every few seconds, and replaces waking Claude for every finished background task.

  python jobq.py add NAME [--cwd DIR] -- COMMAND...   queue a job (also starts the runner if needed)
  python jobq.py wait NAME [--timeout 3600]           block until NAME ends; exit code = the job's
  python jobq.py status                               table of recent jobs
  python jobq.py run                                  the runner (started for you by `add`)
  python jobq.py log NAME [-n 40]                     tail of a job's log

Claude starts `wait` once in the background and is woken once, when the job ends.
Queue folder: env JOBQ_DIR, default ~/.ytf/jobq. Standard library only; Windows and POSIX.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import time

QDIR = os.path.expanduser(os.environ.get("JOBQ_DIR", "~/.ytf/jobq"))
JOBS = os.path.join(QDIR, "jobs")
LOGS = os.path.join(QDIR, "logs")
PIDFILE = os.path.join(QDIR, "runner.pid")
IS_WIN = os.name == "nt"


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def jpath(name):
    return os.path.join(JOBS, name + ".json")


def read(name):
    try:
        with open(jpath(name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write(job):
    tmp = jpath(job["name"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    os.replace(tmp, jpath(job["name"]))


def alive(pid):
    if not pid:
        return False
    if IS_WIN:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def runner_pid():
    try:
        with open(PIDFILE) as f:
            return int(f.read().strip() or 0)
    except (FileNotFoundError, ValueError):
        return 0


def ensure_runner():
    if alive(runner_pid()):
        return
    args = [sys.executable, os.path.abspath(__file__), "run"]
    log = open(os.path.join(QDIR, "runner.log"), "a")
    if IS_WIN:
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
        subprocess.Popen(args, stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    else:
        subprocess.Popen(args, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(50):
        if alive(runner_pid()):
            return
        time.sleep(0.1)


def all_jobs():
    out = []
    for fn in os.listdir(JOBS):
        if fn.endswith(".json"):
            j = read(fn[:-5])
            if j:
                out.append(j)
    return sorted(out, key=lambda j: j["seq"])


def cmd_add(a):
    if not a.command:
        sys.exit("give the command after --")
    old = read(a.name)
    if old and old["status"] in ("queued", "running"):
        sys.exit(f"{a.name} is already {old['status']}")
    seq = max([j["seq"] for j in all_jobs()] + [0]) + 1
    write({"name": a.name, "seq": seq, "cmd": a.command, "cwd": os.path.abspath(a.cwd),
           "status": "queued", "added": now(), "started": None, "ended": None, "rc": None})
    ensure_runner()
    ahead = sum(1 for j in all_jobs() if j["status"] in ("queued", "running") and j["seq"] < seq)
    print(f"queued {a.name} ({ahead} ahead)")


def cmd_run(a):
    if alive(runner_pid()) and runner_pid() != os.getpid():
        print("runner already running")
        return
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    time.sleep(0.3)
    if runner_pid() != os.getpid():  # another runner started at the same moment and won
        return
    # a job left "running" by a crash is failed, not silently re-run
    for j in all_jobs():
        if j["status"] == "running":
            j.update(status="failed", rc=-1, ended=now(), note="runner restarted")
            write(j)
    idle_since = time.time()
    while True:
        q = [j for j in all_jobs() if j["status"] == "queued"]
        if not q:
            if a.idle_exit and time.time() - idle_since > a.idle_exit:
                break
            time.sleep(2)
            continue
        j = q[0]
        j.update(status="running", started=now(), pid=None)
        write(j)
        with open(os.path.join(LOGS, j["name"] + ".log"), "w", encoding="utf-8", errors="replace") as log:
            log.write(f"$ {' '.join(shlex.quote(c) for c in j['cmd'])}\n")
            log.flush()
            try:
                p = subprocess.Popen(j["cmd"], cwd=j["cwd"], stdout=log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL,
                                     # no console window: closing it killed jobs (rc 0xC000013A)
                                     creationflags=0x08000000 if IS_WIN else 0)
                j["pid"] = p.pid
                write(j)
                rc = p.wait()
            except OSError as e:
                log.write(f"\nstart failed: {e}\n")
                rc = 127
        j.update(status="done" if rc == 0 else "failed", rc=rc, ended=now())
        write(j)
        idle_since = time.time()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass


def tail(name, n):
    try:
        with open(os.path.join(LOGS, name + ".log"), encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-n:])
    except FileNotFoundError:
        return ""


def cmd_wait(a):
    t0 = time.time()
    while True:
        j = read(a.name)
        if not j:
            sys.exit(f"no job {a.name}")
        if j["status"] in ("done", "failed"):
            print(f"{a.name}: {j['status']} rc={j['rc']} {j['started']} -> {j['ended']}")
            print(tail(a.name, a.n), end="")
            sys.exit(0 if j["status"] == "done" else (j["rc"] or 1))
        if j["status"] == "queued" and not alive(runner_pid()):
            ensure_runner()
        if a.timeout and time.time() - t0 > a.timeout:
            print(f"{a.name}: still {j['status']} after {a.timeout}s")
            sys.exit(124)
        time.sleep(5)


def cmd_status(a):
    jobs = all_jobs()[-a.n:]
    print(f"runner: {'on' if alive(runner_pid()) else 'off'}")
    for j in jobs:
        print(f"{j['seq']:4d} {j['status']:7s} rc={str(j['rc']):4s} {j['added']}  {j['name']}")


def cmd_log(a):
    print(tail(a.name, a.n), end="")


def main():
    for st in (sys.stdout, sys.stderr):  # cp1251 consoles: never crash on a character
        try:
            st.reconfigure(errors="replace")
        except Exception:
            pass
    os.makedirs(JOBS, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="op", required=True)
    p = sp.add_parser("add"); p.add_argument("name"); p.add_argument("--cwd", default=".")
    p = sp.add_parser("run"); p.add_argument("--idle-exit", type=float, default=0)
    p = sp.add_parser("wait"); p.add_argument("name"); p.add_argument("--timeout", type=float, default=0)
    p.add_argument("-n", type=int, default=15)
    p = sp.add_parser("status"); p.add_argument("-n", type=int, default=20)
    p = sp.add_parser("log"); p.add_argument("name"); p.add_argument("-n", type=int, default=40)
    # split at the first "--" ourselves: argparse.REMAINDER swallows --cwd (Python 3.12+)
    argv = sys.argv[1:]
    rest = []
    if "--" in argv:
        i = argv.index("--")
        argv, rest = argv[:i], argv[i + 1:]
    a = ap.parse_args(argv)
    if a.op == "add":
        a.command = rest
    {"add": cmd_add, "run": cmd_run, "wait": cmd_wait, "status": cmd_status, "log": cmd_log}[a.op](a)


if __name__ == "__main__":
    main()
