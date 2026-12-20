"""Keep five-minute Pages snapshots current via the repository workflow."""
import argparse
import fcntl
import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

REPO = "JinbaoSite/StrategyQuant"
WORKFLOW = "strategyquant-pages.yml"
SITE = "https://dongjinbao.com/StrategyQuant/simulation.js"
PERIOD = 300
GRACE = 25


def published():
    with urlopen(f"{SITE}?check={time.time_ns()}", timeout=15) as response:
        raw = response.read().decode().strip()
    snapshot = json.loads(raw.removeprefix("window.simulation=").removesuffix(";"))
    return snapshot["end"] if snapshot.get("interval") == PERIOD else 0


def gh(*args):
    return subprocess.run(["gh", *args, "--repo", REPO], check=True, timeout=45,
                          capture_output=True, text=True).stdout


def ensure_update():
    target = int(time.time()-GRACE) // PERIOD * PERIOD
    try:
        if published() >= target:
            logging.info("Already published through %s", datetime.fromtimestamp(target, timezone.utc))
            return
    except (OSError, ValueError, KeyError) as error:
        logging.warning("Could not read public snapshot: %s", error)
    runs = json.loads(gh("run", "list", "--workflow", WORKFLOW, "--branch", "main",
                         "--limit", "5", "--json", "createdAt,status,conclusion"))
    for run in runs:
        started = datetime.fromisoformat(run["createdAt"].replace("Z", "+00:00")).timestamp()
        # An early run can still build the preceding slot during settlement.
        if (started >= target and run["status"] != "completed") or (
                started >= target + 15 and run["conclusion"] == "success"):
            logging.info("Current period already handled by Actions")
            return
    gh("workflow", "run", WORKFLOW, "--ref", "main")
    logging.info("Dispatched simulation for %s", datetime.fromtimestamp(target, timezone.utc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="check publication once and exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with Path(__file__).with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_NB | fcntl.LOCK_EX)
        except BlockingIOError:
            logging.info("A publication monitor is already running")
            return
        while True:
            try:
                ensure_update()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                if args.once:
                    raise
                logging.exception("Dispatch check failed")
            if args.once:
                return
            # Align to the clock rather than accumulating request duration.
            time.sleep(PERIOD - (time.time()-GRACE) % PERIOD)


if __name__ == "__main__":
    main()
