"""Frozen signals and a paper-only account. No order client or trading credentials."""
from dataclasses import dataclass, field
import math

import numpy as np
import pandas as pd

HOUR = 3600
STEP = 300
FEE_RATE = 0.00075
MAINTENANCE_RATE = 0.005
SYMBOLS = ("BTC_USDT", "ETH_USDT")
WINDOWS = (6, 12, 24, 48, 96, 192, 384, 768)


def confirm_direction(signal, discount):
    if not discount:
        return signal
    disagree = signal[:, 0] * signal[:, 1] < 0
    return np.where(disagree[:, None], signal * (1 - discount), signal)


class Market:
    def load_features(self, inputs):
        self.clock = inputs[0].t.to_numpy()
        features, bars, channels = [], [], []
        for frame in inputs:
            close = frame.c
            returns = np.log(close).diff()
            true_range = pd.concat([frame.h - frame.l, (frame.h - close.shift()).abs(),
                                    (frame.l - close.shift()).abs()], axis=1).max(axis=1)
            atr = true_range.ewm(span=48, adjust=False).mean()
            price_vol = returns.ewm(span=96, adjust=False).std().clip(lower=0.0005)
            trend = [(np.log(close / close.shift(window)) / (price_vol * np.sqrt(window))).clip(-4, 4)
                     for window in WINDOWS]
            channel = []
            for window in WINDOWS:
                high, low = frame.h.rolling(window).max(), frame.l.rolling(window).min()
                channel.append((2 * (close - low) / (high - low).clip(lower=0.00001) - 1) * 2)
            volume = np.log1p(frame.v)
            extra = [np.log(atr / close).clip(-12, -1), (volume - volume.rolling(168).mean()).clip(-3, 3),
                     frame.rate.rolling(72).sum() * 1000, trend[3] * trend[5],
                     trend[0] * np.sign(trend[-1])]
            features.append(np.column_stack(trend + extra))
            channels.append(np.column_stack(channel))
            bars.append(np.column_stack([frame.o, frame.h, frame.l, close, frame.rate, atr]))
        self.features = np.nan_to_num(np.stack(features, axis=1))
        self.channels = np.nan_to_num(np.stack(channels, axis=1))
        self.bars = np.ascontiguousarray(np.stack(bars, axis=1))


def smooth_score(signal, span, weight):
    if span <= 1:
        return signal
    memory = pd.DataFrame(signal).ewm(span=span, adjust=False).mean().to_numpy()
    return np.ascontiguousarray((1 - weight) * signal + weight * memory)


def filter_trend(scores, features, window, mode, level, factor):
    if mode is None:
        return scores
    aligned = np.sign(scores) * features[:, :, window]
    reduce = aligned < level if mode == "opposing" else aligned > level
    return np.where(reduce, scores * factor, scores)


def predictors(data, family):
    core = data.features
    if family == "core":
        return core
    opening, high, low, close, _, atr = np.moveaxis(data.bars, -1, 0)
    peer = core[:, ::-1, :]
    extras = [data.channels[:, :, [2, 4, 6]], (core - peer)[:, :, [1, 3, 5]],
              np.stack([(close - opening) / atr, (2 * close - high - low) / atr,
                        (high - low) / atr, core[:, :, 0] * core[:, :, 9],
                        core[:, :, 3] * core[:, :, 10]], axis=-1).clip(-8, 8)]
    if family == "calendar":
        weekday_angle = 2 * np.pi * ((data.clock // 86400 + 3) % 7) / 7
        calendar = np.stack([np.sin(weekday_angle), np.cos(weekday_angle),
                             np.sin(2 * weekday_angle), np.cos(2 * weekday_angle)], axis=-1)
        extras.append(np.repeat(calendar[:, None, :], 2, axis=1))
    return np.concatenate([core, *extras], axis=-1)


def score(inputs, model, standardized_clip=None):
    normalized = (inputs - model["mean"]) / model["scale"]
    if standardized_clip is not None:
        normalized = np.clip(normalized, -standardized_clip, standardized_clip)
    return np.clip((normalized @ model["weights"]) / model["prediction_scale"], -4, 4)


def combine(original, challenger, momentum, mix, anchored):
    if anchored:
        strength = abs(0.5 * (original + momentum))
        mix = mix * np.clip((1.5 - strength) / 0.75, 0, 1)
    return original * (1 - mix) + challenger * mix


def frozen_scores(data, model):
    if model.get("type") != "direction_v1":
        return score(data.features, model)
    config = model["config"]
    return combine(score(data.features, model["original"]),
                   score(predictors(data, config["family"]), model["challenger"], 6),
                   data.features[:, :, 0], config["mix"], config["anchored"])


@dataclass
class Account:
    cash: float = 1000
    peak: float = 1000
    drawdown: float = 0
    quantity: float = 0
    entry: float = 0
    asset: int = 0
    stop: float = 0
    target: float = 0
    entered: int = 0
    fees: float = 0
    funding: float = 0
    initial_distance: float = 0
    cash_at_entry: float = 0
    next_entry: int = 0
    consecutive_losses: int = 0
    bucket_losses: dict = field(default_factory=dict)

    def mark(self, equity):
        self.peak = max(self.peak, equity)
        self.drawdown = max(self.drawdown, 1 - max(0, equity) / self.peak)

    def commission(self, value):
        cost = abs(value) * FEE_RATE
        self.fees += cost
        self.cash -= cost

    def step(self, stamp, bars, previous, scores, params, slip, final=False, *, interval=HOUR):
        hour = int(stamp) // HOUR
        hour_open = stamp % HOUR == 0
        hour_close = (stamp + interval) % HOUR == 0
        scheduled = hour_open and hour % params["cadence"] == 0
        active = bool(self.quantity)
        symbol = self.asset if active else int(np.argmax(abs(scores)))
        opening, high, low, close, rate, atr = bars[symbol]
        side = np.sign(self.quantity if active else scores[symbol])
        entry_key = ("btc", "eth")[symbol] + ("_long_threshold" if side > 0 else "_short_threshold")
        scope = params.get("loss_scope", 0)
        bucket = str(symbol if scope == 1 else int(side < 0) if scope == 2 else 2 * symbol + int(side < 0))
        reason, exit_at, entry_size = "", 0., 0.
        if active:
            payment = self.quantity * opening * rate
            self.cash -= payment
            self.funding += payment
            self.mark(self.cash + self.quantity * (opening - self.entry))
            if side * (opening - self.stop) <= 0:
                reason, exit_at = "stop", opening
            elif side * (opening - self.target) >= 0:
                reason, exit_at = "target", self.target
            elif hour - self.entered >= params["duration"] or (scheduled and scores[symbol] * side < -params.get("exit_threshold", params["threshold"])):
                reason, exit_at = "timeout_or_flip", opening
        elif scheduled and hour >= self.next_entry and abs(scores[symbol]) > params.get(entry_key, params["threshold"]) and self.cash > 0:
            self.cash_at_entry = self.cash
            self.entry = opening * (1 + side * slip)
            distance = np.clip(params["stop_atr"] * previous[symbol, 5], 0.003 * self.entry, 0.2 * self.entry)
            self.initial_distance = distance
            scale = max(0.15, 1 - params["brake"] * (1 - self.cash / self.peak))
            budget = self.cash * scale * min(params["risk"] / distance, params["leverage"] / self.entry)
            if params.get("drawdown_budget", 0) > 0:
                buffer = max(0., self.cash - 0.60 * self.peak)
                budget = min(budget, params["drawdown_budget"] * buffer /
                             (distance + self.entry * 2 * (FEE_RATE + 0.0002)))
            lot = (0.0001, 0.01)[symbol]
            budget *= params.get(entry_key.replace("_threshold", "_size"), 1.)
            if 0 < params.get("loss_count", 0) <= self.consecutive_losses:
                budget *= params["loss_scale"]
            if scope and self.bucket_losses.get(bucket, 0) >= params["bucket_trigger"]:
                budget *= params["bucket_size"]
            if params.get("throttle_from", 0) > 0:
                upper = params["throttle_until"]
                ratio = (upper - (1 - self.cash / self.peak)) / (upper - params["throttle_from"])
                budget *= min(1., max(.05, ratio))
            gate = params.get(("btc_atr_gate", "eth_atr_gate")[symbol], 0)
            activity = previous[symbol, 5] / previous[symbol, 3]
            if (gate > 0 and activity > gate) or (gate < 0 and activity < -gate):
                budget *= params["atr_size"]
            self.quantity = entry_size = side * math.floor(budget / lot) * lot
            self.asset, self.entered = symbol, hour
            self.stop = self.entry - side * distance
            reward = params.get("long_reward" if side > 0 else "short_reward", params["reward"])
            self.target = self.entry + side * reward * distance
            self.commission(self.quantity * self.entry)
        if self.quantity and not reason:
            adverse, favorable = (low, high) if side > 0 else (high, low)
            stop_hit = side * (adverse - self.stop) <= 0
            target_hit = side * (favorable - self.target) >= 0
            worst = self.stop if stop_hit else adverse
            self.mark(self.cash + self.quantity * ((self.target if target_hit else favorable) - self.entry))
            trough = self.cash + self.quantity * (worst - self.entry)
            self.mark(trough)
            if trough <= MAINTENANCE_RATE * abs(self.quantity) * worst:
                self.cash, self.quantity, reason = 0., 0., "liquidation"
            elif stop_hit:
                reason, exit_at = "stop", self.stop
            elif target_hit:
                reason, exit_at = "target", self.target
            elif final:
                reason, exit_at = "end", close
            elif hour_close and params["trail"]:
                trailing = close - side * params["trail"] * atr
                self.stop = (max if side > 0 else min)(self.stop, trailing)
            if hour_close and not reason and params.get("protect_at", 0) > 0 and side * (close - self.entry) >= params["protect_at"] * self.initial_distance:
                self.stop = (max if side > 0 else min)(self.stop, self.entry)
            if hour_close and not reason and params.get("lock_after", 0) > 0 and side * (close - self.entry) >= params["lock_after"] * self.initial_distance:
                protected_price = self.entry + params["lock_fraction"] * (close - self.entry)
                self.stop = (max if side > 0 else min)(self.stop, protected_price)
        if exit_at:
            exit_at *= 1 - side * slip
            self.cash += self.quantity * (exit_at - self.entry)
            self.commission(self.quantity * exit_at)
            self.quantity = 0.
            self.consecutive_losses = self.consecutive_losses + 1 if self.cash < self.cash_at_entry else 0
            if scope:
                self.bucket_losses[bucket] = self.bucket_losses.get(bucket, 0) + 1 if self.cash < self.cash_at_entry else 0
            if self.cash < self.cash_at_entry:
                self.next_entry = hour + params.get("loss_pause", 0)
        equity = self.cash + self.quantity * (close - self.entry)
        self.mark(equity)
        return dict(equity=equity, max_drawdown=self.drawdown, entry_quantity=entry_size,
                    exit_price=exit_at, exit_reason=reason, open_quantity=self.quantity,
                    asset=SYMBOLS[symbol], entry_price=self.entry if entry_size else 0.,
                    stop=self.stop if self.quantity else None, target=self.target if self.quantity else None)


def features(inputs, report):
    data = Market()
    data.load_features(inputs)
    model, params = report["model"], report["parameters"]
    learned = frozen_scores(data, model)
    window = params["window"]
    trend = data.features[:, :, window]
    if params["style"] == "breakout":
        trend = data.channels[:, :, window]
    if params["style"] == "pullback":
        trend = 0.8 * trend - 0.55 * data.features[:, :, 0]
    signal = params["blend"] * learned + (1 - params["blend"]) * trend
    signal = confirm_direction(signal, params.get("disagreement_discount", 0))
    signal = smooth_score(signal, params.get("score_span", 1), params.get("score_memory", 0))
    return data.bars, filter_trend(signal, data.features, params.get("filter_window", 0),
                                   params.get("filter_mode"), params.get("filter_level", 0),
                                   params.get("filter_factor", 1))
