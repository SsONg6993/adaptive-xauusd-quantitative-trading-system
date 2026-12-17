"""Broker-clock to UTC conversion for bulk MT5 history.

MT5 reports bar and tick times as broker wall-clock time encoded like a UTC epoch.
The live path infers one whole-hour offset from a fresh tick (see time_normalization),
which is enough for "now" but not for history that spans a daylight-saving change.
History therefore needs the broker's clock rule. Most gold brokers, Vantage included,
run New York time + 7 hours (UTC+3 in US summer, UTC+2 in US winter), so the broker
day rolls over at 17:00 New York.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from axq.mt5.time_normalization import MT5TimeNormalizationError

NEW_YORK = ZoneInfo("America/New_York")
NEW_YORK_TO_BROKER = timedelta(hours=7)
DEFAULT_BROKER_CLOCK = "new-york+7"
MAX_VERIFICATION_TICK_AGE = timedelta(minutes=2)
TERMINAL_SYNC_WAIT = timedelta(seconds=30)
_FIXED = re.compile(r"^utc([+-])(\d{1,2})$")


@dataclass(frozen=True)
class BrokerClock:
    """A broker clock rule: New York + 7h, or a fixed whole-hour UTC offset."""

    spec: str
    fixed_offset: timedelta | None = None

    @classmethod
    def parse(cls, spec: str) -> BrokerClock:
        normalized = spec.strip().lower()
        if normalized == DEFAULT_BROKER_CLOCK:
            return cls(DEFAULT_BROKER_CLOCK)
        match = _FIXED.match(normalized)
        if match is None:
            raise ValueError(
                f"unsupported broker clock {spec!r}; use {DEFAULT_BROKER_CLOCK!r} "
                "or a fixed whole-hour offset such as 'utc+2'"
            )
        hours = int(match.group(2))
        if hours > 14:
            raise ValueError("broker UTC offset must be within 14 hours")
        sign = -1 if match.group(1) == "-" else 1
        return cls(f"utc{match.group(1)}{hours}", timedelta(hours=sign * hours))

    def offset_at(self, at: datetime) -> timedelta:
        """Broker time minus UTC at the given instant."""
        if at.tzinfo is None:
            raise ValueError("offset lookup requires a timezone-aware datetime")
        if self.fixed_offset is not None:
            return self.fixed_offset
        utc_offset = at.astimezone(NEW_YORK).utcoffset()
        assert utc_offset is not None
        return utc_offset + NEW_YORK_TO_BROKER


def broker_epochs_to_utc(epochs: pd.Series, clock: BrokerClock) -> pd.Series:
    """Convert MT5 epoch seconds (broker wall clock) to true UTC timestamps."""
    wall = pd.to_datetime(epochs.astype("int64"), unit="s")
    if clock.fixed_offset is not None:
        return (wall - clock.fixed_offset).dt.tz_localize(UTC)
    new_york_wall = wall - NEW_YORK_TO_BROKER
    localized = new_york_wall.dt.tz_localize(NEW_YORK, ambiguous="NaT", nonexistent="NaT")
    unresolved = localized.isna() & new_york_wall.notna()
    if unresolved.any():
        first = new_york_wall[unresolved].iloc[0] + NEW_YORK_TO_BROKER
        raise MT5TimeNormalizationError(
            f"broker time {first} falls in a New York daylight-saving transition hour"
        )
    return localized.dt.tz_convert(UTC)


def broker_epoch_seconds_to_utc(raw_epoch_seconds: float, clock: BrokerClock) -> datetime:
    """Convert one MT5 epoch (broker wall clock, seconds, may be fractional) to true UTC."""
    if raw_epoch_seconds <= 0:
        raise MT5TimeNormalizationError("broker timestamp must be positive")
    wall = datetime.fromtimestamp(raw_epoch_seconds, tz=UTC).replace(tzinfo=None)
    if clock.fixed_offset is not None:
        return (wall - clock.fixed_offset).replace(tzinfo=UTC)
    new_york_wall = wall - NEW_YORK_TO_BROKER
    earlier = new_york_wall.replace(tzinfo=NEW_YORK, fold=0)
    later = new_york_wall.replace(tzinfo=NEW_YORK, fold=1)
    if earlier.utcoffset() != later.utcoffset():
        raise MT5TimeNormalizationError(
            f"broker time {wall} falls in a New York daylight-saving transition hour"
        )
    return earlier.astimezone(UTC)


def utc_to_broker_wall(at: datetime, clock: BrokerClock) -> datetime:
    """UTC instant -> the broker wall-clock value MT5 compares range bounds against."""
    if at.tzinfo is None:
        raise ValueError("request bounds must be timezone-aware")
    return at.astimezone(UTC) + clock.offset_at(at)


def verify_broker_clock(
    clock: BrokerClock,
    *,
    raw_tick_time: int,
    observed_at: datetime,
    max_tick_age: timedelta = MAX_VERIFICATION_TICK_AGE,
) -> timedelta:
    """Fail closed unless a fresh broker tick agrees with the configured clock now."""
    if observed_at.tzinfo is None:
        raise ValueError("observed_at must be timezone-aware")
    expected = clock.offset_at(observed_at)
    tick_utc = datetime.fromtimestamp(raw_tick_time, tz=UTC) - expected
    age = observed_at - tick_utc
    if age < -timedelta(seconds=2) or age > max_tick_age:
        raise MT5TimeNormalizationError(
            f"broker clock {clock.spec!r} does not match a fresh broker tick "
            f"(implied tick age {age.total_seconds():.0f}s). Either the clock rule is wrong "
            "for this broker or the market is closed; check the broker's server time."
        )
    return expected


def verify_terminal_clock(
    mt5: Any,
    symbol: str,
    clock: BrokerClock,
    *,
    wait: timedelta | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> timedelta:
    """Verify the clock against the terminal's latest tick.

    A terminal that was just launched serves its cached pre-shutdown tick until it
    syncs with the server, so stale ticks are retried for up to `wait`.
    """
    deadline = datetime.now(UTC) + (TERMINAL_SYNC_WAIT if wait is None else wait)
    while True:
        tick = mt5.symbol_info_tick(symbol)
        if tick is None or not getattr(tick, "time", 0):
            raise MT5TimeNormalizationError(f"no broker tick for {symbol}: {mt5.last_error()}")
        try:
            return verify_broker_clock(
                clock, raw_tick_time=int(tick.time), observed_at=datetime.now(UTC)
            )
        except MT5TimeNormalizationError:
            if datetime.now(UTC) >= deadline:
                raise
        sleep(1.0)


def rates_to_utc_frame(rates: Any, clock: BrokerClock) -> pd.DataFrame:
    """MT5 rates array -> DataFrame whose `timestamp` column is the true UTC bar open."""
    frame = pd.DataFrame(rates)
    if frame.empty:
        return frame.rename(columns={"time": "timestamp"})
    timestamps = broker_epochs_to_utc(frame.pop("time"), clock)
    frame.insert(0, "timestamp", timestamps)
    return frame


__all__ = [
    "DEFAULT_BROKER_CLOCK",
    "BrokerClock",
    "broker_epoch_seconds_to_utc",
    "broker_epochs_to_utc",
    "rates_to_utc_frame",
    "utc_to_broker_wall",
    "verify_broker_clock",
    "verify_terminal_clock",
]
