"""One poll of the hourly check, returning the screen text."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from axq.hourly_check.feed import ALLOWED_MT5_CALLS, H1Feed, MarketUnavailable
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
from axq.mt5.history_time import BrokerClock

HISTORY_START = datetime(2020, 1, 1, tzinfo=UTC)
REFIT_EVERY = timedelta(days=1)
LEVEL_REACH = 2.0


@dataclass(frozen=True)
class _Fitted:
    at: datetime
    range_model: RangeModel
    direction_model: DirectionModel
    report: ValidationReport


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
        self.feed = H1Feed(
            mt5,
            history_start=history_start,
            symbol=symbol,
            clock=clock,
            terminal=terminal,
            sleep=sleep,
        )
        self.journal = journal
        self.cache_dir = cache_dir
        self.first_month = first_month
        self._fitted: _Fitted | None = None

    def close(self) -> None:
        self.feed.close()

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
            market = self.feed.poll(now)
        except MarketUnavailable as exc:
            return render_status(str(exc), now)
        completed, candle_open = market.completed, market.candle_open
        fitted = self._fit(completed, now)
        self.journal.score_pending(completed)
        size = fitted.range_model.forecast(completed, pd.Timestamp(candle_open))
        prob_up = fitted.direction_model.prob_up(completed)
        self.journal.record(
            HourlyForecast(
                candle_open=candle_open,
                made_at=now,
                open_price=float(market.forming["open"]),
                expected=size.expected,
                low80=size.low80,
                high80=size.high80,
                prob_up=prob_up,
            )
        )
        shown = size if range_gate_passes(fitted.report) else None
        reach = LEVEL_REACH * (size.expected if shown else naive_range(completed))
        above, below = key_levels(market.bars, price=market.price, half_width=reach)
        return render_check(
            CheckView(
                now=now,
                candle_open=candle_open,
                price=market.price,
                size=shown,
                prob_up=prob_up,
                bucket_hit=fitted.report.direction_buckets.get(bucket_for(prob_up)),
                above=above,
                below=below,
                record=self.journal.track_record(now),
            )
        )


__all__ = ["ALLOWED_MT5_CALLS", "HourlyCheckRunner"]
