from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd
import pytest

from axq.gold_workspace import validation
from axq.gold_workspace.model import fit_excursion_model, upcoming_hours
from axq.gold_workspace.validation import HorizonReport, gate_problem, walk_forward
from tests.hourly_check_support import make_bars

BARS = make_bars(4000, range_of=lambda _t, i: 1.5 + (i * 7919 % 13) / 4)
BARS = BARS[BARS.timestamp.dt.dayofweek < 5].reset_index(drop=True)


def test_touch_probability_falls_with_distance_and_is_one_at_the_price() -> None:
    model = fit_excursion_model(BARS, 4)
    scale = model.scale(BARS, datetime(2024, 6, 12, 10, tzinfo=UTC))

    up = [model.touch_probability(d, scale) for d in (0.0, 1.0, 3.0, 8.0, 500.0)]
    down = [model.touch_probability(-d, scale) for d in (1.0, 3.0, 8.0, 500.0)]

    assert up[0] == 1.0 and up[-1] == 0.0
    assert up == sorted(up, reverse=True) and down == sorted(down, reverse=True)
    assert 0 < up[2] < up[1] < 1


def test_touch_probability_matches_what_happened() -> None:
    model = fit_excursion_model(BARS.iloc[:2000], 1)
    later = BARS.iloc[1900:].reset_index(drop=True)
    said, real = [], []
    for i in range(130, len(later) - 1, 7):
        history = later.iloc[: i + 1]
        opens = later.timestamp.iloc[i + 1].to_pydatetime()
        said.append(model.touch_probability(1.0, model.scale(history, opens)))
        real.append(later.high.iloc[i + 1] - later.close.iloc[i] >= 1.0)

    assert sum(said) / len(said) == pytest.approx(sum(real) / len(real), abs=0.1)


def test_upcoming_hours_skip_the_daily_break_and_weekend() -> None:
    # Friday 15:30 New York (20:30 UTC): 1.5 trading hours remain before the weekend.
    hours = upcoming_hours(datetime(2026, 12, 18, 20, 30, tzinfo=UTC), 4)

    # Reopens Sunday 18:00 New York = 23:00 UTC.
    assert hours == [(20, 0.5), (21, 1.0), (23, 1.0), (0, 1.0), (1, 0.5)]


def test_active_hours_ahead_raise_the_scale() -> None:
    bars = make_bars(3000, range_of=lambda t, _i: 8.0 if t.hour in (13, 14) else 2.0)
    model = fit_excursion_model(bars, 1)

    busy = model.scale(bars, datetime(2024, 5, 6, 13, tzinfo=UTC))
    quiet = model.scale(bars, datetime(2024, 5, 6, 3, tzinfo=UTC))

    assert busy > 2.5 * quiet


def test_width_band_is_ordered() -> None:
    model = fit_excursion_model(BARS, 4)
    width = model.width(model.scale(BARS, datetime(2024, 6, 12, 10, tzinfo=UTC)))

    assert 0 < width.low80 < width.expected < width.high80


def test_walk_forward_labels_never_reach_the_test_quarter(monkeypatch: pytest.MonkeyPatch) -> None:
    latest: list[pd.Timestamp] = []
    real = validation.fit_excursion_model

    def spy(bars: pd.DataFrame, horizon: int) -> Any:
        latest.append(bars.timestamp.max())
        return real(bars, horizon)

    monkeypatch.setattr(validation, "fit_excursion_model", spy)

    report = walk_forward(BARS, 4, first_quarter="2024-04-01")

    # The model is given only bars before the quarter, so no label can use a test bar.
    assert latest[0] < pd.Timestamp("2024-04-01", tz="UTC")
    assert 0 < report.brier < 0.25 and report.samples > 1000
    assert sum(row.count for row in report.calibration) == report.samples


def _report(**changes: Any) -> HorizonReport:
    values: dict[str, Any] = {
        "horizon": 4, "samples": 9000, "brier": 0.12, "naive_brier": 0.13,
        "recent_brier": 0.12, "recent_naive_brier": 0.13, "calibration_error": 0.01,
        "band_coverage": 0.8, "calibration": [], "through": "2026-11-30",
    }
    return HorizonReport(**(values | changes))


def test_gate() -> None:
    assert gate_problem(_report()) is None
    assert gate_problem(_report(brier=0.131)) is not None
    assert gate_problem(_report(recent_brier=0.14)) is not None
    assert gate_problem(_report(calibration_error=0.031)) is not None
    assert gate_problem(_report(band_coverage=0.74)) is not None
    assert gate_problem(_report(band_coverage=float("nan"))) is not None


def test_report_round_trips_json() -> None:
    report = walk_forward(BARS, 1, first_quarter="2024-04-01")

    assert HorizonReport.from_json(report.to_json()) == report
