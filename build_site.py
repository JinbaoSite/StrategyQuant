"""Build StrategyQuant's static history and hourly paper snapshots."""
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
from engine import Account, features, HOUR, SYMBOLS, WINDOWS, FEE_RATE, MAINTENANCE_RATE

ROOT = Path(__file__).resolve().parent
RUN = ROOT / "research"
CUT = pd.Timestamp("2025-01-01", tz="UTC")
END = pd.Timestamp("2026-12-14", tz="UTC")
SITE = ROOT / "docs"
NAMES = {
    "1": "宽幅通道突破", "2": "慢速区间突破", "7": "五日方向轮动", "9": "双币通道择时",
    "12": "月度趋势跟踪", "129": "双日回归预测", "267": "长周期回归", "297": "回调信号增强",
    "675": "长线动量跟踪", "1298": "日内趋势择时", "2977": "双周期回调", "5564": "短线通道突破",
    "11429": "动量趋势跟踪", "cross-period": "跨周期动量", "drawdown-caps": "动态仓位控制",
    "drawdown-min": "回撤自适应", "drawdown-refined": "分向风险控制", "drawdown20": "低杠杆组合",
    "forecast-accuracy": "方向分类预测", "forecast-risk": "多模型择时", "holding-3-accuracy": "日间动量预测",
    "holding-3": "四日趋势跟踪", "refined-1": "双币动量增强", "robust-targets": "非对称止盈",
    "target-5000-dd40": "组合趋势跟踪"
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
    style = "model" if p["blend"] == 1 or config else p["style"]
    return dict(id=key, name=NAMES[key], category=style, params=p, window=WINDOWS[p["window"]],
                model=("组合模型" if config["anchored"] else "方向分类") if config else "岭回归",
                series=series.round(5).tolist(), drawdowns=drawdowns, intraday=base["drawdown"],
                fees=base["fees"], funding=base["funding"], trades=records)


def load_market(symbol, end):
    # Use the existing, validated public-data downloader. Never open the live ledger.
    seed = pd.read_csv(ROOT / "seed" / (symbol + ".csv.gz"))
    parts = [seed]
    for t in range(runner.START, end, 720*HOUR):
        parts.append(runner.download(symbol, t, min(end, t + 720*HOUR)-HOUR))
    return runner.validate(pd.concat(parts, ignore_index=True), np.arange(runner.START-2400*HOUR, end, HOUR))


def mark_close(symbol, end):
    """The same closed hour as the simulation. Missing marks must not block a replay."""
    try:
        response = requests.get(runner.API + "candlesticks", params={
            "contract": "mark_" + symbol, "from": end - HOUR, "to": end - 1,
            "interval": "1h",
        }, timeout=(5, 10))
        response.raise_for_status()
        for row in response.json():
            if int(row["t"]) == end - HOUR:
                value = float(row["c"])
                if np.isfinite(value) and value > 0:
                    return value
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    print(f"{symbol}: mark unavailable, using the hourly trade close")
    return None


def replay(inputs, report):
    bars, scores = features(inputs, report)
    account = Account()
    events = []
    for i in range(2400, len(bars)):
        t = int(inputs[0].t.iat[i])
        event = account.step(t, bars[i], bars[i-1], scores[i-1], report["parameters"], 0.0002)
        events.append(dict(event, t=t))
    frame = pd.DataFrame(events)
    return dict(series=[1000, *frame.equity.round(5).tolist()], trades=trades(frame),
                position=SYMBOLS[account.asset].split("_")[0], qty=round(account.quantity, 5),
                entry=account.entry, stop=account.stop, target=account.target,
                cash=account.cash, opened=account.entered * HOUR if account.quantity else None,
                fees=account.fees, funding=account.funding, drawdown=account.drawdown)


def load_reports(mode):
    # For hourly builds, only model coefficients need to be supplied privately.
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["history", "simulation"])
    args = parser.parse_args()
    reports = load_reports(args.only)
    if args.only != "simulation":
        write("strategies", dict(end=int(END.timestamp()), items=[historical(k, d) for k, d in reports.items()]))
        print("Historical strategies:", len(reports))
    if args.only != "history":
        end = int((time.time()-15)//HOUR)*HOUR
        if end <= runner.START:
            raise ValueError("No completed simulation hours")
        with ThreadPoolExecutor(2) as pool:
            inputs = list(pool.map(lambda sym: load_market(sym, end), SYMBOLS))
            marks = list(pool.map(lambda sym: mark_close(sym, end), SYMBOLS))
        quotes = {sym.split("_")[0]: {"close": float(frame.c.iat[-1]), "mark": mark}
                  for sym, frame, mark in zip(SYMBOLS, inputs, marks)}
        items = {k: replay(inputs, d) for k, d in reports.items()}
        write("simulation", dict(start=runner.START, end=end, quotes=quotes,
                                 feeRate=FEE_RATE, maintenanceRate=MAINTENANCE_RATE, items=items))
        print("Simulation through", pd.Timestamp(end, unit="s", tz="UTC"), len(items), "strategies")


if __name__ == "__main__":
    main()
