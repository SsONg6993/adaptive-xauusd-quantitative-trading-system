"""How far price is likely to travel in the next hours, and so how likely a level is touched.

The next excursion is scaled by recent volatility times the usual activity of the hours ahead;
the distribution of past scaled excursions then gives a probability for any distance. It says
nothing about direction, which showed no edge at any tested horizon (2026-12-21 decision log).

`bars` is a frame of completed H1 bars: `timestamp` (tz-aware UTC open), open, high, low, close.
Horizons count trading hours, so closed hours are skipped.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
import numpy.typing as npt
import pandas as pd

from axq.hourly_check.feed import scheduled_open

FAST_BARS = 24
SLOW_BARS = 120
BAND = (0.10, 0.50, 0.90)
Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Width:
    expected: float
    low80: float
    high80: float


def recent_volatility(bars: pd.DataFrame) -> pd.Series:
    """Blend of the last day's and last week's mean hourly range, known at each bar's close."""
    ranges = (bars["high"] - bars["low"]).astype(float)
    blend: pd.Series = 0.5 * ranges.rolling(FAST_BARS).mean() + 0.5 * ranges.rolling(
        SLOW_BARS
    ).mean()
    return blend


def excursions(bars: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """For each bar: farthest move up/down from its close over the next `horizon` bars."""
    high = bars["high"][::-1].rolling(horizon).max()[::-1].shift(-1)
    low = bars["low"][::-1].rolling(horizon).min()[::-1].shift(-1)
    return pd.DataFrame({"up": high - bars["close"], "down": bars["close"] - low}).astype(float)


def upcoming_hours(now: datetime, trading_hours: int) -> list[tuple[int, float]]:
    """(UTC hour, share of that hour) for the next `trading_hours` of regular market time."""
    at = now.astimezone(UTC)
    remaining = float(trading_hours)
    hours: list[tuple[int, float]] = []
    while remaining > 1e-9:
        following = at.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        if scheduled_open(at):
            share = min((following - at).total_seconds() / 3600, remaining)
            hours.append((at.hour, share))
            remaining -= share
        at = following
    return hours


def activity_ahead(bars: pd.DataFrame, horizon: int, hour_factor: dict[int, float]) -> pd.Series:
    """Same quantity as `ExcursionModel.activity`, from the bars that actually followed."""
    factor = bars["timestamp"].dt.hour.map(hour_factor).fillna(1.0).astype(float) ** 2
    total: pd.Series = factor[::-1].rolling(horizon).sum()[::-1].shift(-1)
    return total**0.5


@dataclass(frozen=True)
class ExcursionModel:
    horizon: int
    hour_factor: dict[int, float]
    up: Array
    down: Array
    width_quantiles: tuple[float, float, float]

    def activity(self, now: datetime) -> float:
        ahead = upcoming_hours(now, self.horizon)
        return float(sum(w * self.hour_factor.get(h, 1.0) ** 2 for h, w in ahead) ** 0.5)

    def scale(self, completed: pd.DataFrame, now: datetime) -> float:
        tail = completed.iloc[-SLOW_BARS:]
        return float(recent_volatility(tail).iloc[-1]) * self.activity(now)

    def touch_probability(self, distance: float, scale: float) -> float:
        """Chance that price travels `distance` (signed, + is up) within the horizon."""
        if distance == 0:
            return 1.0
        past = self.up if distance > 0 else self.down
        return float(self._share_reaching(past, np.array([abs(distance) / scale]))[0])

    def width(self, scale: float) -> Width:
        low, mid, high = self.width_quantiles
        return Width(expected=mid * scale, low80=low * scale, high80=high * scale)

    @staticmethod
    def _share_reaching(past: Array, scaled: Array) -> Array:
        share: Array = 1.0 - np.searchsorted(past, scaled, side="left") / len(past)
        return share

    def touch_probabilities(self, side: str, scaled: Array) -> Array:
        return self._share_reaching(self.up if side == "up" else self.down, scaled)


def fit_excursion_model(bars: pd.DataFrame, horizon: int) -> ExcursionModel:
    bars = bars.reset_index(drop=True)
    ranges = (bars["high"] - bars["low"]).astype(float)
    ratio = ranges / ranges.rolling(FAST_BARS).mean().shift(1)
    medians = ratio.groupby(bars["timestamp"].dt.hour).median().dropna()
    hour_factor = {int(str(h)): float(v) for h, v in medians.items()}
    scale = recent_volatility(bars) * activity_ahead(bars, horizon, hour_factor)
    moves = excursions(bars, horizon).div(scale, axis=0).dropna()
    low, mid, high = (moves["up"] + moves["down"]).quantile(list(BAND))
    return ExcursionModel(
        horizon=horizon,
        hour_factor=hour_factor,
        up=np.sort(moves["up"].to_numpy(dtype=np.float64)),
        down=np.sort(moves["down"].to_numpy(dtype=np.float64)),
        width_quantiles=(float(low), float(mid), float(high)),
    )


__all__ = [
    "ExcursionModel",
    "Width",
    "activity_ahead",
    "excursions",
    "fit_excursion_model",
    "recent_volatility",
    "upcoming_hours",
]
