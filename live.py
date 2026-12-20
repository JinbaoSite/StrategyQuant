"""Minute paper trading and publication. No order API or working-tree commits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path
import subprocess
import tempfile
import time
from datetime import datetime, timezone

import build_site
from engine import STEP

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


class Publisher:
    """Publish once per five-minute slot, using a private Git index."""
    def __init__(self):
        self.end = 0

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
        if args.once:
            tick(publisher.publish)
            return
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
                    logging.exception("模拟失败，下轮从已收盘行情补算")
                time.sleep(STEP - (time.time()-GRACE) % STEP)


if __name__ == "__main__":
    main()
