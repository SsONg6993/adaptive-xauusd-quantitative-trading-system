"""Read-only H1 market feed shared by the hourly check and the gold workspace.

Only market-data calls are made (see `ALLOWED_MT5_CALLS`): no account, order, or position
access. Every bar time goes through the broker clock rule and is verified against a fresh tick.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from axq.mt5.history_time import (
    DEFAULT_BROKER_CLOCK,
    BrokerClock,
    rates_to_utc_frame,
    utc_to_broker_wall,
    verify_terminal_clock,
)
from axq.mt5.time_normalization import MT5TimeNormalizationError

ALLOWED_MT5_CALLS = frozenset(
    {
        "initialize",
        "shutdown",
        "last_error",
        "symbol_select",
        "symbol_info_tick",
        "copy_rates_range",
        "TIMEFRAME_H1",
    }
)
BAR = timedelta(hours=1)
BAR_COLUMNS = ["timestamp", "open", "high", "low", "close"]
CHUNK = timedelta(days=5 * 365)
RECENT_WINDOW = timedelta(days=5)
SYNC_ATTEMPTS = 15
SYNC_PAUSE_SECONDS = 2.0
NEW_YORK = ZoneInfo("America/New_York")
CLOSED_MESSAGE = "休市中，下一根开盘后自动更新"
UNSYNCED_MESSAGE = (
    "现在应该是交易时间，但 MT5 还没有最新行情：可能刚启动还在同步、断线了，或今天是假日。"
    "30 秒后自动重试。"
)


class MarketUnavailable(Exception):
    """No current numbers can be shown; the message says why in the user's words."""


@dataclass(frozen=True)
class Market:
    """Completed bars plus the candle that is forming now."""

    completed: pd.DataFrame
    forming: pd.Series

    @property
    def candle_open(self) -> datetime:
        opened: datetime = self.forming["timestamp"].to_pydatetime()
        return opened

    @property
    def price(self) -> float:
        return float(self.forming["close"])

    @property
    def bars(self) -> pd.DataFrame:
        return pd.concat([self.completed, self.forming.to_frame().T.astype(self.completed.dtypes)])


def scheduled_open(now: datetime) -> bool:
    """Regular gold hours in New York time: Sun 18:00 to Fri 17:00, closed daily 17:00-18:00."""
    local = now.astimezone(NEW_YORK)
    weekday = local.weekday()
    if weekday == 5:
        return False
    if weekday == 6:
        return local.hour >= 18
    if weekday == 4:
        return local.hour < 17
    return local.hour != 17


def _has_forming_candle(history: pd.DataFrame, now: datetime) -> bool:
    return not history.empty and bool(history["timestamp"].iloc[-1] + BAR > now)


class H1Feed:
    def __init__(
        self,
        mt5: Any,
        *,
        history_start: datetime,
        symbol: str = "XAUUSD",
        clock: BrokerClock | None = None,
        terminal: str | None = None,
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        self.mt5 = mt5
        self.symbol = symbol
        self.clock = clock or BrokerClock.parse(DEFAULT_BROKER_CLOCK)
        self.terminal = terminal
        self.history_start = history_start
        self.history: pd.DataFrame | None = None
        self._sleep = sleep
        self._connected = False
        self._sync_waited = False

    def poll(self, now: datetime) -> Market:
        """The current market, or `MarketUnavailable` with the reason."""
        try:
            self._connect()
            history = self._synced_history(now)
            if not _has_forming_candle(history, now):
                raise MarketUnavailable(
                    UNSYNCED_MESSAGE if scheduled_open(now) else CLOSED_MESSAGE
                )
            # Every poll, not once per candle: a dropped connection must not leave old prices up.
            verify_terminal_clock(self.mt5, self.symbol, self.clock, wait=timedelta(0))
        except (ConnectionError, OSError) as exc:
            self.close()
            raise MarketUnavailable(f"{exc}。30 秒后自动重试。") from exc
        except MT5TimeNormalizationError as exc:
            raise MarketUnavailable(
                "MT5 的报价不是最新的（可能断线了），或服务器时钟规则不对，暂不显示数字。"
                f"30 秒后自动重试。\n详情：{exc}"
            ) from exc
        return Market(completed=history.iloc[:-1], forming=history.iloc[-1])

    def close(self) -> None:
        if self._connected:
            self.mt5.shutdown()
            self._connected = False

    def _connect(self) -> None:
        if self._connected:
            return
        kwargs = {"path": self.terminal} if self.terminal else {}
        if not self.mt5.initialize(**kwargs):
            raise MarketUnavailable(
                f"MT5 未连接：{self.mt5.last_error()}。请先打开并登录 MT5，30 秒后自动重试。"
            )
        self.mt5.symbol_select(self.symbol, True)
        self._connected = True
        self._sync_waited = False

    def _download(self, start: datetime, end: datetime) -> pd.DataFrame:
        """MT5 rejects requests spanning too many bars, so long history comes in chunks."""
        parts: list[pd.DataFrame] = []
        while start < end:
            stop = min(start + CHUNK, end)
            rates = self.mt5.copy_rates_range(
                self.symbol,
                self.mt5.TIMEFRAME_H1,
                utc_to_broker_wall(start, self.clock),
                utc_to_broker_wall(stop, self.clock),
            )
            if rates is None:
                raise ConnectionError(f"取数失败：{self.mt5.last_error()}")
            if len(rates):
                parts.append(rates_to_utc_frame(rates, self.clock)[BAR_COLUMNS])
            start = stop
        if not parts:
            return pd.DataFrame(columns=BAR_COLUMNS)
        frame = pd.concat(parts).drop_duplicates("timestamp", keep="last")
        return frame.reset_index(drop=True)

    def _refresh_history(self, now: datetime) -> pd.DataFrame:
        if self.history is None or self.history.empty:
            self.history = self._download(self.history_start, now + BAR)
        else:
            # Reach back to the last known bar so a long pause leaves no hole.
            known = self.history["timestamp"].iloc[-1].to_pydatetime()
            recent = self._download(min(known, now - RECENT_WINDOW), now + BAR)
            merged = pd.concat([self.history, recent])
            self.history = (
                merged.drop_duplicates("timestamp", keep="last")
                .sort_values("timestamp")
                .reset_index(drop=True)
            )
        return self.history

    def _synced_history(self, now: datetime) -> pd.DataFrame:
        """A just-launched terminal serves cached bars until it syncs; give it time once."""
        history = self._refresh_history(now)
        if self._sync_waited or not scheduled_open(now):
            return history
        self._sync_waited = True
        for _ in range(SYNC_ATTEMPTS):
            if _has_forming_candle(history, now):
                break
            self._sleep(SYNC_PAUSE_SECONDS)
            self.history = None
            history = self._refresh_history(now)
        return history


__all__ = ["ALLOWED_MT5_CALLS", "BAR", "H1Feed", "Market", "MarketUnavailable", "scheduled_open"]
