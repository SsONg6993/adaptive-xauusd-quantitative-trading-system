"""Size and direction models for the H1 candle that is forming.

`bars` is always a frame of completed H1 bars: `timestamp` (tz-aware UTC bar open), `open`,
`high`, `low`, `close`, in chronological order.

A feasibility study (2026-12-18, walk-forward 2022-01..2026-11) found the next candle's size is
predictable (corr 0.75 for recent range x hour-of-day) while its colour is close to a coin flip
(~51%). The size model is that simple, validated method; the direction model is a deliberately
plain regularised logistic regression whose probability is shown next to its tested hit rate.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline, make_pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

RANGE_LOOKBACK = 24
TYPICAL_DAYS = 20
BAND_QUANTILES = (0.10, 0.90)


def _ranges(bars: pd.DataFrame) -> pd.Series:
    return (bars["high"] - bars["low"]).astype(float)


def naive_range(history: pd.DataFrame) -> float:
    """Mean high-low of the last 24 completed bars."""
    return float(_ranges(history).iloc[-RANGE_LOOKBACK:].mean())


@dataclass(frozen=True)
class RangeForecast:
    expected: float
    low80: float
    high80: float
    vs_typical: float


@dataclass(frozen=True)
class RangeModel:
    hour_factor: dict[int, float]
    band_low: float
    band_high: float

    def expected_for(self, history: pd.DataFrame, candle_open: pd.Timestamp) -> float:
        return naive_range(history) * self.hour_factor.get(candle_open.hour, 1.0)

    def forecast(self, history: pd.DataFrame, candle_open: pd.Timestamp) -> RangeForecast:
        expected = self.expected_for(history, candle_open)
        since = history["timestamp"].iloc[-1] - pd.Timedelta(days=TYPICAL_DAYS)
        recent = history[history["timestamp"] > since]
        same_hour = _ranges(recent)[recent["timestamp"].dt.hour == candle_open.hour]
        typical = float(same_hour.median()) if len(same_hour) else float("nan")
        vs_typical = expected / typical if typical > 0 else 1.0
        return RangeForecast(
            expected=expected,
            low80=expected * self.band_low,
            high80=expected * self.band_high,
            vs_typical=vs_typical,
        )


def fit_range_model(bars: pd.DataFrame) -> RangeModel:
    ranges = _ranges(bars)
    base_before = ranges.rolling(RANGE_LOOKBACK).mean().shift(1)
    hours = bars["timestamp"].dt.hour
    ratio = (ranges / base_before).replace([np.inf, -np.inf], np.nan)
    factor = ratio.groupby(hours).median().dropna()
    hour_factor = {int(str(h)): float(v) for h, v in factor.items()}
    expected = base_before * hours.map(hour_factor)
    realised = (ranges / expected).replace([np.inf, -np.inf], np.nan).dropna()
    low, high = realised.quantile(list(BAND_QUANTILES))
    return RangeModel(hour_factor=hour_factor, band_low=float(low), band_high=float(high))


def direction_features(bars: pd.DataFrame) -> pd.DataFrame:
    c, o, h, low = (bars[k].astype(float) for k in ("close", "open", "high", "low"))
    true_range = pd.concat(
        [h - low, (h - c.shift()).abs(), (low - c.shift()).abs()], axis=1
    ).max(axis=1)
    atr = true_range.rolling(14).mean()
    f = pd.DataFrame(index=bars.index)
    for n in (1, 2, 3, 6, 12, 24, 72):
        f[f"ret{n}"] = (c - c.shift(n)) / atr
    f["body"] = (c - o) / atr
    f["range"] = (h - low) / atr
    f["upper_wick"] = (h - np.maximum(o, c)) / atr
    f["lower_wick"] = (np.minimum(o, c) - low) / atr
    for n in (20, 50, 200):
        f[f"ema{n}"] = (c - c.ewm(span=n).mean()) / atr
    gain = c.diff().clip(lower=0).rolling(14).mean()
    loss = (-c.diff().clip(upper=0)).rolling(14).mean()
    f["rsi"] = 100 - 100 / (1 + gain / loss)
    f["atr_ratio"] = atr / atr.rolling(200).mean()
    span = h.rolling(24).max() - low.rolling(24).min()
    f["pos24"] = (c - low.rolling(24).min()) / span
    colour = pd.Series(np.sign(c - o), index=bars.index)
    f["streak"] = colour.groupby((colour != colour.shift()).cumsum()).cumcount().add(1) * colour
    return f.replace([np.inf, -np.inf], np.nan)


def direction_training_set(bars: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Features at bar t, target `next close > next open`, only where t+1 is the next hour."""
    features = direction_features(bars)
    next_body = bars["close"].shift(-1) - bars["open"].shift(-1)
    contiguous = (bars["timestamp"].shift(-1) - bars["timestamp"]) == pd.Timedelta(hours=1)
    usable = features.notna().all(axis=1) & contiguous & next_body.notna()
    return features[usable], (next_body[usable] > 0).astype(int)


@dataclass(frozen=True)
class DirectionModel:
    pipeline: Pipeline

    def prob_up(self, history: pd.DataFrame) -> float:
        last = direction_features(history).iloc[[-1]]
        if last.isna().any(axis=None):
            return 0.5
        return float(self.pipeline.predict_proba(last)[0, 1])


def fit_direction_model(bars: pd.DataFrame) -> DirectionModel:
    x, y = direction_training_set(bars)
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500))
    pipeline.fit(x, y)
    return DirectionModel(pipeline=pipeline)


__all__ = [
    "DirectionModel",
    "RangeForecast",
    "RangeModel",
    "direction_features",
    "direction_training_set",
    "fit_direction_model",
    "fit_range_model",
    "naive_range",
]
