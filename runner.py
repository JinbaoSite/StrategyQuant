"""Read complete hourly bars and funding rates from Gate public endpoints."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from engine import HOUR

START = int(datetime(2026, 12, 15, tzinfo=timezone.utc).timestamp())
API = "https://api.gateio.ws/api/v4/futures/usdt/"
COLS = ["t", "v", "c", "h", "l", "o", "rate"]


def validate(frame, clock):
    if not np.array_equal(frame.t, clock) or not np.isfinite(frame[COLS].to_numpy()).all():
        raise ValueError("missing, duplicate or invalid hourly data")
    if ((frame.l <= 0) | (frame.v < 0) | (frame.h < frame[["o", "c"]].max(axis=1)) |
            (frame.l > frame[["o", "c"]].min(axis=1))).any():
        raise ValueError("invalid OHLCV")
    return frame[COLS]


def download(symbol, first, last):
    def get(endpoint, start, **options):
        response = requests.get(API + endpoint, params={"contract": symbol, "from": start,
                                "to": last+HOUR-1, **options}, timeout=(8, 25))
        response.raise_for_status()
        return pd.DataFrame(response.json())
    clock = np.arange(first, last+1, HOUR)
    bars = get("candlesticks", first, interval="1h").astype(float).set_index("t").sort_index()
    bars = bars.loc[first:last]
    # Include the preceding settlement even when the requested hour has no payment.
    funding_start = first // (8*HOUR) * (8*HOUR)
    events = get("funding_rate", funding_start, limit=1000)
    rates = events.set_index("t").r.astype(float).sort_index()
    rates.index = (rates.index.astype(int)+60)//HOUR*HOUR
    rates = rates.loc[funding_start:last]
    if not np.isfinite(rates).all() or not np.array_equal(rates.index, np.arange(funding_start,last+1,8*HOUR)):
        raise ValueError(f"{symbol}: unexpected funding schedule")
    bars = bars.join(rates.rename("rate")).fillna({"rate": 0}).reset_index()
    return validate(bars, clock)
