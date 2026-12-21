"""One poll of the hourly check against a MetaTrader5 module, returning the screen text.

Only market-data calls are made (see `ALLOWED_MT5_CALLS`): no account, order, or position
access. Every bar time goes through the broker clock rule and is verified against a fresh tick.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from axq.hourly_check.journal import HourlyForecast, Journal
from axq.hourly_check.levels import key_levels
from axq.hourly_check.models import (
    DirectionModel,
    RangeModel,
    fit_direction_model,
    fit_range_model,
    naive_range,
)
from axq.hourly_check.render import CheckView, render_check, render_status
from axq.hourly_check.validation import (
    ValidationReport,
    bucket_for,
    range_gate_passes,
    walk_forward,
)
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
HISTORY_START = datetime(2020, 1, 1, tzinfo=UTC)
RECENT_WINDOW = timedelta(days=5)
REFIT_EVERY = timedelta(days=1)
LEVEL_REACH = 2.0
BAR = timedelta(hours=1)
SYNC_ATTEMPTS = 15
SYNC_PAUSE_SECONDS = 2.0
NEW_YORK = ZoneInfo("America/New_York")
CLOSED_MESSAGE = "休市中，下一根开盘后自动更新"
UNSYNCED_MESSAGE = (
    "现在应该是交易时间，但 MT5 还没有最新行情：可能刚启动还在同步、断线了，或今天是假日。"
    "30 秒后自动重试。"
)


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


@dataclass(frozen=True)
class _Fitted:
    at: datetime
    range_model: RangeModel
    direction_model: DirectionModel
    report: ValidationReport


def _has_forming_candle(history: pd.DataFrame, now: datetime) -> bool:
    return not history.empty and bool(history["timestamp"].iloc[-1] + BAR > now)


class HourlyCheckRunner:
    def __init__(
        self,
        mt5: Any,
        journal: Journal,
        cache_dir: Path,
        *,
        symbol: str = "XAUUSD",
        clock: BrokerClock | None = None,
        terminal: str | None = None,
        history_start: datetime = HISTORY_START,
        first_month: str = "2022-01",
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        self.mt5 = mt5
        self.journal = journal
        self.cache_dir = cache_dir
        self.symbol = symbol
        self.clock = clock or BrokerClock.parse(DEFAULT_BROKER_CLOCK)
        self.terminal = terminal
        self.history_start = history_start
        self.first_month = first_month
        self._sleep = sleep
        self._connected = False
        self._sync_waited = False
        self._history: pd.DataFrame | None = None
        self._fitted: _Fitted | None = None

    def close(self) -> None:
        if self._connected:
            self.mt5.shutdown()
            self._connected = False

    def _connect(self) -> str | None:
        if self._connected:
            return None
        kwargs = {"path": self.terminal} if self.terminal else {}
        if not self.mt5.initialize(**kwargs):
            return f"MT5 未连接：{self.mt5.last_error()}。请先打开并登录 MT5，30 秒后自动重试。"
        self.mt5.symbol_select(self.symbol, True)
        self._connected = True
        self._sync_waited = False
        return None

    def _download(self, start: datetime, end: datetime) -> pd.DataFrame:
        rates = self.mt5.copy_rates_range(
            self.symbol,
            self.mt5.TIMEFRAME_H1,
            utc_to_broker_wall(start, self.clock),
            utc_to_broker_wall(end, self.clock),
        )
        if rates is None:
            raise ConnectionError(f"取数失败：{self.mt5.last_error()}")
        frame = rates_to_utc_frame(rates, self.clock)
        return frame[["timestamp", "open", "high", "low", "close"]] if len(frame) else frame

    def _refresh_history(self, now: datetime) -> pd.DataFrame:
        if self._history is None or self._history.empty:
            self._history = self._download(self.history_start, now + BAR)
        else:
            # Reach back to the last known bar so a long pause leaves no hole.
            known = self._history["timestamp"].iloc[-1].to_pydatetime()
            recent = self._download(min(known, now - RECENT_WINDOW), now + BAR)
            merged = pd.concat([self._history, recent])
            self._history = (
                merged.drop_duplicates("timestamp", keep="last")
                .sort_values("timestamp")
                .reset_index(drop=True)
            )
        return self._history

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
            self._history = None
            history = self._refresh_history(now)
        return history

    def _fit(self, completed: pd.DataFrame, now: datetime) -> _Fitted:
        if self._fitted is None or now - self._fitted.at >= REFIT_EVERY:
            report = walk_forward(completed, first_month=self.first_month)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / "validation.json").write_text(report.to_json(), encoding="utf-8")
            self._fitted = _Fitted(
                at=now,
                range_model=fit_range_model(completed),
                direction_model=fit_direction_model(completed),
                report=report,
            )
        return self._fitted

    def step(self, now: datetime) -> str:
        try:
            return self._step(now)
        except (ConnectionError, OSError) as exc:
            self.close()
            return render_status(f"{exc}。30 秒后自动重试。", now)
        except MT5TimeNormalizationError as exc:
            return render_status(
                "MT5 的报价不是最新的（可能断线了），或服务器时钟规则不对，暂不显示数字。"
                f"30 秒后自动重试。\n详情：{exc}",
                now,
            )

    def _step(self, now: datetime) -> str:
        problem = self._connect()
        if problem:
            return render_status(problem, now)
        history = self._synced_history(now)
        if not _has_forming_candle(history, now):
            return render_status(UNSYNCED_MESSAGE if scheduled_open(now) else CLOSED_MESSAGE, now)
        # Every poll, not once per candle: a dropped connection must not leave old prices up.
        verify_terminal_clock(self.mt5, self.symbol, self.clock, wait=timedelta(0))
        last = history.iloc[-1]
        candle_open = last["timestamp"].to_pydatetime()
        completed = history.iloc[:-1]
        fitted = self._fit(completed, now)
        self.journal.score_pending(completed)
        size = fitted.range_model.forecast(completed, pd.Timestamp(candle_open))
        prob_up = fitted.direction_model.prob_up(completed)
        self.journal.record(
            HourlyForecast(
                candle_open=candle_open,
                made_at=now,
                open_price=float(last["open"]),
                expected=size.expected,
                low80=size.low80,
                high80=size.high80,
                prob_up=prob_up,
            )
        )
        shown = size if range_gate_passes(fitted.report) else None
        reach = LEVEL_REACH * (size.expected if shown else naive_range(completed))
        price = float(last["close"])
        above, below = key_levels(history, price=price, half_width=reach)
        return render_check(
            CheckView(
                now=now,
                candle_open=candle_open,
                price=price,
                size=shown,
                prob_up=prob_up,
                bucket_hit=fitted.report.direction_buckets.get(bucket_for(prob_up)),
                above=above,
                below=below,
                record=self.journal.track_record(now),
            )
        )


__all__ = ["ALLOWED_MT5_CALLS", "HourlyCheckRunner"]
