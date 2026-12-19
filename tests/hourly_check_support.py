"""Synthetic H1 bars for hourly-check tests."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd


def make_bars(
    n: int,
    *,
    start: str = "2024-01-01 00:00",
    range_of: Callable[[pd.Timestamp, int], float] | None = None,
    seed: int = 7,
    start_price: float = 2000.0,
) -> pd.DataFrame:
    """Contiguous hourly UTC bars; `range_of(timestamp, index)` sets each bar's high-low."""
    rng = np.random.default_rng(seed)
    times = pd.date_range(start, periods=n, freq="h", tz="UTC")
    rows = []
    price = start_price
    for i, t in enumerate(times):
        width = range_of(t, i) if range_of else 2.0
        body = rng.uniform(-0.4, 0.4) * width
        open_ = price
        close = open_ + body
        low = min(open_, close) - (width - abs(body)) / 2
        high = low + width
        rows.append((t, open_, high, low, close))
        price = close
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close"])
