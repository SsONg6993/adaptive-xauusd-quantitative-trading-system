"""Everything the workspace page shows, computed from the read-only H1 feed."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

from axq.gold_workspace.journal import STEPS_PCT, Forecast, ForecastJournal, TrackRecord
from axq.gold_workspace.model import ExcursionModel, Width, fit_excursion_model
from axq.gold_workspace.validation import HorizonReport, gate_problem, walk_forward
from axq.hourly_check.feed import H1Feed
from axq.hourly_check.levels import Level, cap_round_numbers, key_levels

# Gold bars before 2018-04 are daily bars mislabelled as H1 on this terminal.
HISTORY_START = datetime(2018, 4, 1, tzinfo=UTC)
HORIZONS = {1: "1 小时内", 4: "4 小时内", 23: "1 天内"}
REFIT_EVERY = timedelta(days=1)
REUSE_FOR = timedelta(seconds=10)


def probability_text(probability: float | None) -> str:
    if probability is None:
        return "暂不显示"
    if probability < 0.01:
        return "不到 1%"
    if probability > 0.99:
        return "超过 99%"
    return f"{probability:.0%}"


@dataclass(frozen=True)
class _Fitted:
    model: ExcursionModel
    report: HorizonReport
    problem: str | None


@dataclass(frozen=True)
class HorizonView:
    horizon: int
    label: str
    problem: str | None
    width: Width | None
    report: HorizonReport
    model: ExcursionModel
    scale: float


@dataclass(frozen=True)
class Snapshot:
    now: datetime
    price: float
    horizons: list[HorizonView]
    levels: list[Level]
    record: TrackRecord

    def touch(self, level: float) -> list[float | None]:
        """Chance of touching `level` within each horizon; None while a horizon is hidden."""
        distance = level - self.price
        return [
            None if v.problem else v.model.touch_probability(distance, v.scale)
            for v in self.horizons
        ]


class GoldWorkspace:
    def __init__(
        self,
        mt5: Any,
        runtime_dir: Path,
        *,
        terminal: str | None = None,
        history_start: datetime = HISTORY_START,
        first_quarter: str = "2021-01-01",
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        self.feed = H1Feed(mt5, history_start=history_start, terminal=terminal, sleep=sleep)
        self.journal = ForecastJournal(runtime_dir / "journal.csv")
        self.first_quarter = first_quarter
        self._fitted: dict[int, _Fitted] = {}
        self._fitted_at: datetime | None = None
        self._last: Snapshot | None = None
        self._lock = Lock()  # browser tabs run in threads but share one MT5 connection

    def snapshot(self, now: datetime) -> Snapshot:
        """Current numbers, or `MarketUnavailable` with the reason there are none."""
        with self._lock:
            if self._last and timedelta(0) <= now - self._last.now < REUSE_FOR:
                return self._last
            self._last = None
            self._last = self._compute(now)
            return self._last

    def _fit(self, completed: pd.DataFrame, now: datetime) -> dict[int, _Fitted]:
        if self._fitted_at is None or now - self._fitted_at >= REFIT_EVERY:
            for horizon in HORIZONS:
                report = walk_forward(completed, horizon, first_quarter=self.first_quarter)
                model = fit_excursion_model(completed, horizon)
                self._fitted[horizon] = _Fitted(model, report, gate_problem(report))
            self._fitted_at = now
        return self._fitted

    def _compute(self, now: datetime) -> Snapshot:
        market = self.feed.poll(now)
        fitted = self._fit(market.completed, now)
        self.journal.score_pending(market.completed)
        anchor = float(market.completed["close"].iloc[-1])
        views: list[HorizonView] = []
        reach = 0.0
        for horizon, label in HORIZONS.items():
            model, problem = fitted[horizon].model, fitted[horizon].problem
            at_open = model.scale(market.completed, market.candle_open)
            band = model.width(at_open)
            self.journal.record(
                Forecast(
                    candle_open=market.candle_open,
                    horizon=horizon,
                    made_at=now,
                    anchor=anchor,
                    low80=band.low80,
                    high80=band.high80,
                    probabilities={
                        step: model.touch_probability(anchor * step / 100, at_open)
                        for step in STEPS_PCT
                    },
                )
            )
            scale = model.scale(market.completed, now)
            width = model.width(scale)
            reach = max(reach, width.expected)
            views.append(
                HorizonView(
                    horizon=horizon,
                    label=label,
                    problem=problem,
                    width=None if problem else width,
                    report=fitted[horizon].report,
                    model=model,
                    scale=scale,
                )
            )
        above, below = key_levels(market.bars, price=market.price, half_width=reach)
        return Snapshot(
            now=now,
            price=market.price,
            horizons=views,
            levels=[*reversed(cap_round_numbers(above)), *cap_round_numbers(below)],
            record=self.journal.track_record(now),
        )


__all__ = ["HORIZONS", "GoldWorkspace", "HorizonView", "Snapshot", "probability_text"]
