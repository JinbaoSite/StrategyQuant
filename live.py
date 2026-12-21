"""Minute paper trading and publication. No order API or working-tree commits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone

import build_site
from engine import STEP
import spxw_live as spx

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".live"
BRANCH = "refs/heads/main"
REMOTE = "refs/remotes/origin/main"
FILE = "docs/simulation.js"
PUBLISH = 5 * 60
GRACE = 15


def git(*args, data=None, index=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT":"0"}
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True,
                            text=True, timeout=18, env=env)
    if result.returncode:
        # Do not copy credential-bearing Git URLs to the log.
        raise RuntimeError(f"git {args[0]} failed ({result.returncode})")
    return result.stdout.strip()


def stage_options(index, head, doc):
    """Append a validated local options snapshot to the Gate commit."""
    prior = spx.decode(git("show", head+":"+spx.FILE))
    if doc["updatedAt"] <= prior["updatedAt"]:
        return
    by_day = {r["date"]:r for r in doc["days"]}
    for row in prior["days"]:
        current = by_day.get(row["date"])
        if row["status"] == "open":
            if not current or current["status"] not in ("open", "closed") or any(
                row.get(k) != current.get(k) for k in ("start","kind","call","put","credit")
            ):
                raise ValueError("Incompatible open position")
        elif current != row:
            raise ValueError("Divergent SPXW ledger")
    blob = git("hash-object", "-w", "--stdin", data=spx.encode(doc))
    git("update-index", "--cacheinfo", "100644", blob, spx.FILE, index=index)


class OptionsWorker:
    """One options thread in the Gate process. Only SDK calls use a short-lived child."""
    def __init__(self):
        self.latest = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, name="spxw", daemon=True)

    def run(self):
        logger = logging.getLogger("spxw")
        handler = TimedRotatingFileHandler(STATE/"spxw.log", when="midnight", backupCount=30, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        try:
            with (STATE/"spxw.lock").open("a+") as lock:
                while not self.stop.is_set():
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        logger.warning("Independent SPXW worker already active")
                        self.stop.wait(STEP)
                else:
                    return
                lock.seek(0)
                lock.truncate()
                lock.write(str(os.getpid())+"\n")
                lock.flush()
                logger.info("SPXW joined live.py PID %s",os.getpid())
                while not self.stop.is_set():
                    try:
                        # Hand off a complete immutable-by-convention snapshot.
                        self.latest = spx.minute(spx.now())
                    except Exception:
                        logger.exception("SPXW minute failed")
                    self.stop.wait(STEP-(time.time()-4)%STEP)
        finally:
            logger.removeHandler(handler)
            handler.close()


class Publisher:
    """Publish once per five-minute slot, using a private Git index."""
    def __init__(self, options=None):
        self.options = options
        self.end = 0
        self.options_fallback_slot = 0

    def publish(self, snapshot, data):
        end = snapshot["end"]
        slot = end // PUBLISH * PUBLISH
        if self.end >= slot:
            return
        git("fetch", "--no-tags", "--quiet", "origin", BRANCH+":"+REMOTE)
        head = git("rev-parse", REMOTE)
        raw = git("show", head+":"+FILE)
        if not raw.startswith("window.simulation=") or not raw.endswith(";"):
            raise ValueError("Unexpected main snapshot format")
        self.end = json.loads(raw.removeprefix("window.simulation=")[:-1])["end"]
        if self.end >= slot:
            logging.info("本周期已发布，跳过重复提交")
            return
        blob = git("hash-object", "-w", "--stdin", data="window.simulation="+data.strip()+";\n")
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / "index"
            git("read-tree", head, index=index)
            git("update-index", "--cacheinfo", "100644", blob, FILE, index=index)
            if self.options is not None and self.options.latest is not None:
                try:
                    stage_options(index, head, self.options.latest)
                except Exception:
                    logging.exception("SPXW 快照未通过核对，保留远端记录并发布 Gate")
            tree = git("write-tree", index=index)
        label = datetime.fromtimestamp(end, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        commit = git("commit-tree", tree, "-p", head, "-m", "Paper snapshot "+label)
        git("push", "--quiet", "origin", commit+":"+BRANCH)
        self.end = end
        logging.info("已推送 main %s 行情截至 %s", commit[:10], label)
        # Only advance this checkout when it exactly matches the snapshot's base.
        if (git("branch", "--show-current") == "main" and git("rev-parse", "HEAD") == head
                and not git("status", "--porcelain", "--untracked-files=no")):
            git("merge", "--ff-only", "--quiet", commit)

    def background(self, snapshot, data):
        try:
            if snapshot is None:
                # Gate data may be unavailable during a valid US options session.
                doc = self.options.latest if self.options else None
                if doc:
                    slot = doc["heartbeat"] // PUBLISH
                    if slot > self.options_fallback_slot:
                        spx.publish(doc)
                        self.options_fallback_slot = slot
                return
            self.publish(snapshot, data)
        except Exception:
            logging.exception("发布失败，下一分钟核对远端并重试")


def tick(publish):
    end = int((time.time() - GRACE) // STEP) * STEP
    reports = build_site.load_reports("simulation")
    snapshot = build_site.simulate(reports, end)
    if set(snapshot["items"]) != set(build_site.NAMES) or snapshot["end"] != end:
        raise ValueError("Incomplete simulation")
    snapshot["updatedAt"] = int(time.time())
    data = json.dumps(snapshot, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n"
    tmp = STATE / "simulation.tmp"
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(STATE / "simulation.json")
    for key, account in snapshot["items"].items():
        logging.info("%s 权益 %.2f 持仓 %s %s 已平仓 %d", build_site.NAMES[key],
                     account["series"][-1], account["position"], account["qty"], len(account["trades"]))
    publish(snapshot, data)


def replace_gate(lock, pid):
    """Only replace this checkout's running legacy worker after preflight."""
    if pid<=1 or pid==os.getpid():
        raise SystemExit("无效的旧进程 PID")
    with (STATE/"spxw.lock").open("a+") as options_lock:
        fcntl.flock(options_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Fail before signalling if this host cannot resume both ledgers.
        build_site.load_reports("simulation")
        doc=spx.read()
        if not doc.get("days"):
            raise SystemExit("SPXW 账本缺失")
        if not (ROOT/"seed/us-sessions.json").is_file():
            raise SystemExit("缺少交易日历")
        if not (Path("/proc")/str(pid)).is_dir():
            raise SystemExit("当前环境看不到 Gate 主机进程，未停止原任务")
        fd=os.pidfd_open(pid)
        try:
            proc=Path("/proc")/str(pid)
            lock.seek(0)
            if (lock.read().strip()!=str(pid) or (proc/"cwd").resolve()!=ROOT or
                    b"live.py" not in (proc/"cmdline").read_bytes().split(b"\0") or
                    not any(p.resolve()==ROOT/"live.lock" for p in (proc/"fd").iterdir())):
                raise SystemExit("无法确认原进程身份，未停止原任务")
            signal.pidfd_send_signal(fd,signal.SIGTERM)
            for _ in range(100):
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    time.sleep(.1)
            raise SystemExit("旧进程尚未释放锁，未强制终止")
        finally:
            os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--once", action="store_true")
    group.add_argument("--replace-gate", type=int)
    args = parser.parse_args()
    STATE.mkdir(exist_ok=True, mode=0o700)
    with (ROOT / "live.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_NB | fcntl.LOCK_EX)
        except BlockingIOError:
            if args.replace_gate is None:
                raise SystemExit("已有任务运行")
            replace_gate(lock,args.replace_gate)
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid())+"\n")
        lock.flush()
        handler = TimedRotatingFileHandler(STATE / "live.log", when="midnight",
                                           backupCount=30, encoding="utf-8")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            handlers=[handler])
        logging.info("启动 PID %d，周期 %d 秒", os.getpid(), STEP)
        if args.once:
            tick(Publisher().publish)
            return
        options = OptionsWorker()
        options.thread.start()
        publisher = Publisher(options)
        # Slow Git connections must not delay minute-level risk checks.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = None

            def submit(snapshot, data):
                nonlocal pending
                if pending is None or pending.done():
                    pending = pool.submit(publisher.background, snapshot, data)

            while True:
                try:
                    tick(submit)
                except Exception:
                    logging.exception("Gate 模拟失败，下轮从已收盘行情补算")
                    submit(None, None)
                time.sleep(STEP - (time.time()-GRACE) % STEP)


if __name__ == "__main__":
    main()
