"""Nearby key price levels: today's and yesterday's broker-day high/low and round numbers."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

ROUND_STEP = 10.0
ROUND_LABEL = "整数"
NEW_YORK = "America/New_York"


@dataclass(frozen=True)
class Level:
    price: float
    label: str


def broker_day(timestamps: pd.Series) -> pd.Series:
    """The broker's trading day: it rolls over at 17:00 New York time."""
    new_york = timestamps.dt.tz_convert(NEW_YORK).dt.tz_localize(None)
    day: pd.Series = (new_york + pd.Timedelta(hours=7)).dt.normalize()
    return day


def key_levels(
    history: pd.DataFrame, price: float, half_width: float
) -> tuple[list[Level], list[Level]]:
    """Levels within `half_width` of `price`: (above ascending, below descending)."""
    days = broker_day(history["timestamp"])
    ordered_days = days.drop_duplicates().sort_values()
    candidates: list[Level] = []
    for day, name in zip(ordered_days.iloc[::-1][:2], ("今日", "昨日"), strict=False):
        rows = history[days == day]
        candidates.append(Level(round(float(rows["high"].max()), 2), f"{name}高"))
        candidates.append(Level(round(float(rows["low"].min()), 2), f"{name}低"))
    first = math.ceil((price - half_width) / ROUND_STEP) * ROUND_STEP
    step = first
    while step <= price + half_width:
        candidates.append(Level(step, ROUND_LABEL))
        step += ROUND_STEP
    near = [lv for lv in candidates if abs(lv.price - price) <= half_width and lv.price != price]
    above = sorted((lv for lv in near if lv.price > price), key=lambda lv: lv.price)
    below = sorted((lv for lv in near if lv.price < price), key=lambda lv: -lv.price)
    return above, below


__all__ = ["ROUND_LABEL", "Level", "broker_day", "key_levels"]
