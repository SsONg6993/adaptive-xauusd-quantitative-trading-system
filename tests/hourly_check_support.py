"""Synthetic H1 bars for hourly-check tests."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from axq.mt5.history_time import BrokerClock, utc_to_broker_wall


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


NY7 = BrokerClock.parse("new-york+7")
_ALL = make_bars(
    24 * 166, start="2021-10-01", range_of=lambda _t, i: 1.5 + (i * 7919 % 13) / 4
)
# Weekdays only, like the real market (also avoids the Sunday DST transition hours).
BARS = _ALL[_ALL.timestamp.dt.dayofweek < 5].reset_index(drop=True)
LAST_OPEN = BARS.timestamp.iloc[-1].to_pydatetime()  # Tue 2022-03-15 23:00 UTC = 07:00 MYT


_FAKE_STATE = {"accessed", "connects", "stale_reads", "tick_age"}


class FakeMT5:
    TIMEFRAME_H1 = 16385

    def __init__(self, *, connects: bool = True, stale_reads: int = 0) -> None:
        self.accessed: set[str] = set()
        self.connects = connects
        self.stale_reads = stale_reads  # range reads served from an unsynced terminal's cache
        self.tick_age = timedelta(0)

    def __getattribute__(self, name: str) -> Any:
        if not name.startswith("_") and name not in _FAKE_STATE:
            object.__getattribute__(self, "accessed").add(name)
        return object.__getattribute__(self, name)

    def initialize(self, **kwargs: Any) -> bool:
        return bool(self.connects)

    def shutdown(self) -> None:
        return None

    def last_error(self) -> tuple[int, str]:
        return (-10003, "IPC initialize failed")

    def symbol_select(self, symbol: str, enable: bool) -> bool:
        return True

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        wall = utc_to_broker_wall(datetime.now(UTC) - self.tick_age, NY7)
        return SimpleNamespace(time=int(wall.timestamp()), bid=3000.0)

    def copy_rates_range(
        self, symbol: str, timeframe: int, start: datetime, end: datetime
    ) -> np.ndarray:
        epochs = np.array(
            [int(utc_to_broker_wall(t.to_pydatetime(), NY7).timestamp()) for t in BARS.timestamp]
        )
        keep = (epochs >= start.timestamp()) & (epochs <= end.timestamp())
        if self.stale_reads > 0:
            self.stale_reads -= 1
            keep &= epochs <= epochs[-1] - 10 * 86_400
        dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8")]
        rows = BARS[keep]
        return np.array(
            list(zip(epochs[keep], rows.open, rows.high, rows.low, rows.close, strict=True)),
            dtype=dtype,
        )
