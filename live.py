"""Minute paper trading and publication. No order API or working-tree commits."""
import argparse
import fcntl
import json
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone

import build_site
from engine import STEP

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".live"
BRANCH = "refs/heads/live"
GRACE = 15


def git(*args, data=None):
    result = subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True,
                            text=True, timeout=18, env={**os.environ, "GIT_TERMINAL_PROMPT":"0"})
    if result.returncode:
        # Do not copy credential-bearing Git URLs to the log.
        raise RuntimeError(f"git {args[0]} failed ({result.returncode})")
    return result.stdout.strip()


class Publisher:
    """Build a data-only commit without staging, checking out or force-pushing."""
    def __init__(self):
        self.head = None
        self.end = 0

    def sync(self):
        ref = git("ls-remote", "--heads", "origin", BRANCH)
        if not ref:
            self.head, self.end = "", 0
            return
        git("fetch", "--no-tags", "--quiet", "origin", BRANCH+":refs/remotes/origin/live")
        head = git("rev-parse", "refs/remotes/origin/live")
        if git("ls-tree", "--name-only", head) != "simulation.json":
            raise ValueError("Unexpected files on live branch")
        self.end = json.loads(git("show", head+":simulation.json"))["end"]
        self.head = head

    def publish(self, snapshot, data):
        if self.head is None:
            self.sync()
        end = snapshot["end"]
        if self.end >= end:
            logging.info("远端已包含本时段，跳过重复发布")
            return
        blob = git("hash-object", "-w", "--stdin", data=data)
        tree = git("mktree", data=f"100644 blob {blob}\tsimulation.json\n")
        parent = ["-p", self.head] if self.head else []
        label = datetime.fromtimestamp(end, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        commit = git("commit-tree", tree, *parent, "-m", "Paper snapshot "+label)
        try:
            git("push", "--quiet", "origin", commit+":"+BRANCH)
        except Exception:
            # A timeout can also mean GitHub accepted the push. Recheck before retry.
            self.head = None
            raise
        self.head, self.end = commit, end
        logging.info("已推送 live %s 行情截至 %s", commit[:10], label)


def tick(publisher):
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
    publisher.publish(snapshot, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    STATE.mkdir(exist_ok=True, mode=0o700)
    with (ROOT / "live.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_NB | fcntl.LOCK_EX)
        except BlockingIOError:
            raise SystemExit("已有任务运行")
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid())+"\n")
        lock.flush()
        handler = TimedRotatingFileHandler(STATE / "live.log", when="midnight",
                                           backupCount=30, encoding="utf-8")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            handlers=[handler])
        logging.info("启动 PID %d，周期 %d 秒", os.getpid(), STEP)
        publisher = Publisher()
        while True:
            try:
                tick(publisher)
            except Exception:
                logging.exception("本轮失败，下轮从已收盘行情补算并重试发布")
                if args.once:
                    raise
            if args.once:
                return
            time.sleep(STEP - (time.time()-GRACE) % STEP)


if __name__ == "__main__":
    main()
