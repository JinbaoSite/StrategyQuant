"""Build StrategyQuant's static history and one-minute paper snapshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import base64
import gzip
import os
from pathlib import Path
import time

import numpy as np
import pandas as pd
import requests

import runner
from engine import Account, features, HOUR, STEP, SYMBOLS, WINDOWS, FEE_RATE, MAINTENANCE_RATE

ROOT = Path(__file__).resolve().parent
RUN = ROOT / "research"
if not RUN.exists() and (ROOT.parent / "research").is_dir():
    RUN = ROOT.parent / "research"
CUT = pd.Timestamp("2025-01-01", tz="UTC")
END = pd.Timestamp("2026-12-14", tz="UTC")
SITE = ROOT / "docs"
NAMES = {
    "drawdown-caps": "动态仓位控制",
    "robust-targets": "非对称止盈",
}


def write(name, payload):
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    target = SITE / (name + ".js")
    tmp = target.with_suffix(".tmp")
    tmp.write_text(f"window.{name}={data};\n", encoding="utf-8")
    tmp.replace(target)


def trades(frame):
    result = []
    last = 1000
    for row in frame[(frame.entry_quantity != 0) | frame.exit_reason.ne("")].itertuples():
        if row.entry_quantity:
            position = dict(start=row.t, asset=row.asset.split("_")[0],
                            qty=round(row.entry_quantity, 5), entry=round(row.entry_price, 4))
        if row.exit_reason:
            result.append(dict(position, end=row.t, price=round(row.exit_price, 4),
                               reason=row.exit_reason, pnl=round(row.equity-last, 6)))
            last = row.equity
    return result


def historical(key, report):
    frame = pd.read_csv(RUN / ("trial-" + key) / "equity.csv.gz", keep_default_na=False)
    clock = pd.date_range(CUT, END, freq="h", inclusive="left")
    if not pd.to_datetime(frame.hour_utc, utc=True).equals(pd.Series(clock)):
        raise ValueError(f"Unexpected history for {key}")
    frame["t"] = np.arange(int(CUT.timestamp()), int(END.timestamp()), HOUR)
    records = trades(frame)
    equity = frame.equity.to_numpy()
    base = report["backtest"]
    np.testing.assert_allclose(equity[-1], base["balance"])
    assert len(records) == base["trades"]
    if "wins" in base:
        assert sum(t["pnl"] > 0 for t in records) == base["wins"]
    # Six-hour samples also include every UTC daily close.
    series = np.r_[1000, equity[5::6]]
    drawdowns = {}
    for days in [30, 90, 180, 365, 0]:
        line = np.r_[equity[-24*days-1] if days else 1000, equity[-24*days:]]
        drawdowns[days] = round(float(np.max(1 - line / np.maximum.accumulate(line))), 8)
    p = report["parameters"]
    config = report["model"].get("config")
    return dict(id=key, name=NAMES[key], market="crypto", params=p, window=WINDOWS[p["window"]],
                model=("组合模型" if config["anchored"] else "方向分类") if config else "岭回归",
                series=series.round(5).tolist(), drawdowns=drawdowns, intraday=base["drawdown"],
                fees=base["fees"], funding=base["funding"], trades=records)


def replay(inputs, candles, report, timestamps):
    """Replay from the same starting cash every time, including any missed slots."""
    bars, scores = features(inputs, report)
    account = Account()
    events = []
    params = report["parameters"]
    boundary = 2400 + (runner.SWITCH - runner.START) // HOUR
    for i in range(2400, boundary):
        t = int(inputs[0].t.iat[i])
        event = account.step(t, bars[i], bars[i-1], scores[i-1], params, 0.0002)
        events.append(dict(event, t=t))
    for t, current in zip(timestamps, candles, strict=True):
        interval = 300 if t < runner.MINUTE_START else STEP
        i = boundary + (t - runner.SWITCH) // HOUR
        # Entries use the preceding completed hour. Only the final sub-bar
        # may use this hour's ATR to set a trailing stop for the next hour.
        current[:, 5] = bars[i if (t+interval) % HOUR == 0 else i-1, :, 5]
        event = account.step(t, current, bars[i-1], scores[i-1], params, 0.0002, interval=interval)
        events.append(dict(event, t=t))
    frame = pd.DataFrame(events)
    return dict(series=[1000, *frame.equity.round(5).tolist()], trades=trades(frame),
                position=SYMBOLS[account.asset].split("_")[0], qty=round(account.quantity, 5),
                entry=account.entry, stop=account.stop, target=account.target,
                cash=account.cash, opened=account.entered * HOUR if account.quantity else None,
                fees=account.fees, funding=account.funding, drawdown=account.drawdown)


def load_reports(mode):
    # For local builds, only model coefficients need to be supplied privately.
    encoded = os.environ.get("SQ_MODELS")
    if mode == "simulation" and encoded:
        models = json.loads(gzip.decompress(base64.b64decode(encoded)))
        data = (SITE / "strategies.js").read_text(encoding="utf-8")
        history = json.loads(data.removeprefix("window.strategies=").strip().removesuffix(";"))
        params = {item["id"]: item["params"] for item in history["items"]}
        if set(params) != set(models) or set(params) != set(NAMES):
            raise ValueError("Model set and published strategy list differ")
        return {k: {"model": models[k], "parameters": params[k]} for k in NAMES}
    return {k: json.loads((RUN / ("trial-" + k) / "report.json").read_text()) for k in NAMES}


def simulate(reports, end):
    if end <= runner.MINUTE_START or end % STEP:
        raise ValueError("Expected a closed one-minute interval after cutover")
    with ThreadPoolExecutor(2) as pool:
        inputs, frames = zip(*pool.map(lambda sym: runner.market(sym, end), SYMBOLS))
        marks = list(pool.map(lambda sym: runner.mark_close(sym, end), SYMBOLS))
    quotes = {sym.split("_")[0]: {"close": float(frame.c.iat[-1]), "mark": mark}
              for sym, frame, mark in zip(SYMBOLS, frames, marks)}
    candles = np.empty((len(frames[0]), len(SYMBOLS), 6))
    for i, frame in enumerate(frames):
        candles[:, i, :5] = frame[["o", "h", "l", "c", "rate"]].to_numpy()
    timestamps = runner.timeline(end)
    items = {k: replay(inputs, candles, d, timestamps) for k, d in reports.items()}
    times = [*range(runner.START, runner.SWITCH, HOUR), *timestamps, end]
    # Bound browser work without discarding trades or any execution bars.
    keep = [i for i, t in enumerate(times) if t >= end-7*86400 or t % HOUR == 0]
    for item in items.values():
        if len(item["series"]) != len(times):
            raise ValueError("Equity and timestamp counts differ")
        item["series"] = [item["series"][i] for i in keep]
    return dict(start=runner.START, end=end, interval=STEP, switch=runner.MINUTE_START,
                times=[times[i] for i in keep], quotes=quotes,
                feeRate=FEE_RATE, maintenanceRate=MAINTENANCE_RATE, items=items)


def update(reports):
    # Give Gate a short settlement window. No partially built file is published.
    for attempt in range(3):
        end = int((time.time()-15)//STEP)*STEP
        try:
            snapshot = simulate(reports, end)
            break
        except (requests.RequestException, KeyError, ValueError) as exc:
            if attempt == 2:
                raise
            print(f"Retrying public data after {type(exc).__name__}", flush=True)
            time.sleep(10 * (attempt+1))
    # Keep the successful refresh time distinct from the last closed candle.
    snapshot["updatedAt"] = int(time.time())
    write("simulation", snapshot)
    print("Simulation through", pd.Timestamp(end, unit="s", tz="UTC"), len(reports), "strategies")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["history", "simulation"])
    args = parser.parse_args()
    reports = load_reports(args.only)
    if args.only != "simulation":
        write("strategies", dict(end=int(END.timestamp()), items=[historical(k, d) for k, d in reports.items()]))
        print("Historical strategies:", len(reports))
    if args.only != "history":
        update(reports)


if __name__ == "__main__":
    main()
