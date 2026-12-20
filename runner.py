"""Validated, closed one-minute Gate candles and matching funding events."""
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from engine import HOUR, STEP

ROOT = Path(__file__).resolve().parent
START = int(datetime(2026, 12, 15, tzinfo=timezone.utc).timestamp())
# Preserve the already published hourly ledger up to the change of cadence.
SWITCH = int(datetime(2026, 12, 20, 10, tzinfo=timezone.utc).timestamp())
MINUTE_START = SWITCH + 80 * 60  # 2026-12-20 11:20 UTC, end of the 5m archive
API = "https://api.gateio.ws/api/v4/futures/usdt/"
COLS = ["t", "v", "c", "h", "l", "o", "rate"]
BLOCK = 1440 * STEP  # 1,440 candles, below Gate's per-request limit


def validate(frame, clock):
    if not np.array_equal(frame.t, clock) or not np.isfinite(frame[COLS].to_numpy()).all():
        raise ValueError("missing, duplicate or invalid candle data")
    if ((frame.l <= 0) | (frame.v < 0) | (frame.h < frame[["o", "c"]].max(axis=1)) |
            (frame.l > frame[["o", "c"]].min(axis=1))).any():
        raise ValueError("invalid OHLCV")
    return frame[COLS]


def get(endpoint, symbol, start, end, **options):
    response = requests.get(API + endpoint, params={"contract": symbol, "from": start,
                            "to": end - 1, **options}, timeout=(5, 15))
    response.raise_for_status()
    return pd.DataFrame(response.json())


def download(symbol, first, end):
    bars = get("candlesticks", symbol, first, end, interval="1m").astype(float)
    bars = bars.set_index("t").sort_index().loc[first:end-STEP]
    # Check the preceding settlement too, so an empty response cannot silently
    # erase a funding charge at the start of a new settlement period.
    funding_start = first // (8*HOUR) * (8*HOUR)
    events = get("funding_rate", symbol, funding_start, end, limit=1000)
    rates = events.set_index("t").r.astype(float).sort_index()
    rates.index = (rates.index.astype(int)+60)//HOUR*HOUR
    rates = rates.loc[funding_start:end-STEP]
    if not np.isfinite(rates).all() or not np.array_equal(rates.index, np.arange(funding_start,end,8*HOUR)):
        raise ValueError(f"{symbol}: unexpected funding schedule")
    frame = bars.join(rates.rename("rate")).fillna({"rate": 0}).reset_index()
    return validate(frame, np.arange(first, end, STEP))


def timeline(end):
    return [*range(SWITCH, MINUTE_START, 300), *range(MINUTE_START, end, STEP)]


def market(symbol, end):
    archive = ROOT / ".market-cache"
    archive.mkdir(exist_ok=True)
    blocks = [pd.read_csv(ROOT / "seed" / f"{symbol}-5m.csv", float_precision="round_trip")]
    for first in range(MINUTE_START, end, BLOCK):
        stop = min(end, first + BLOCK)
        path = archive / f"{symbol}-1m-{first}.csv.gz"
        if path.exists() and stop == first + BLOCK:
            frame = pd.read_csv(path, float_precision="round_trip")
        else:
            frame = download(symbol, first, stop)
            if stop == first + BLOCK:
                tmp = path.with_suffix(".tmp")
                frame.to_csv(tmp, index=False, compression="gzip")
                tmp.replace(path)
        blocks.append(frame)
    candles = validate(pd.concat(blocks, ignore_index=True), timeline(end))
    # A partial hour provides no signal or trailing stop until its final bar.
    recent = candles.groupby((candles.t // HOUR) * HOUR).agg(
        v=("v","sum"), c=("c","last"), h=("h","max"), l=("l","min"),
        o=("o","first"), rate=("rate","sum")).reset_index()
    history = [pd.read_csv(ROOT / "seed" / f"{symbol}{suffix}.csv.gz", float_precision="round_trip")
               for suffix in ("", "-hourly")]
    hours = validate(pd.concat([*history, recent], ignore_index=True),
                     np.arange(START - 2400*HOUR, end, HOUR))
    return hours, candles


def mark_close(symbol, end):
    try:
        rows = get("candlesticks", "mark_" + symbol, end-STEP, end, interval="1m")
        value = float(rows.loc[rows.t.astype(int) == end-STEP, "c"].item())
        if np.isfinite(value) and value > 0:
            return value
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        pass
    print(f"{symbol}: mark unavailable, using the one-minute trade close")
    return None
