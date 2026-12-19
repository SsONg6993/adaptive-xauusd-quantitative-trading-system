from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from axq.hourly_check import validation
from axq.hourly_check.validation import (
    ValidationReport,
    bucket_for,
    range_gate_passes,
    walk_forward,
)
from tests.hourly_check_support import make_bars


def _report(mae: float, coverage: float) -> ValidationReport:
    return ValidationReport(
        range_mae=mae,
        naive_mae=10.0,
        band_coverage=coverage,
        direction_buckets={"<2%": (0.51, 900), "2-4%": (0.52, 300), ">=4%": (0.5, 40)},
        months=12,
        last_month="2026-11",
    )


def test_walk_forward_never_sees_test_month(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, pd.Timestamp]] = []

    def spy(name: str, real: Any) -> Any:
        def fit(bars: pd.DataFrame) -> Any:
            seen.append((name, bars.timestamp.max()))
            return real(bars)

        return fit

    monkeypatch.setattr(validation, "fit_range_model", spy("range", validation.fit_range_model))
    monkeypatch.setattr(
        validation, "fit_direction_model", spy("direction", validation.fit_direction_model)
    )
    bars = make_bars(24 * 135, start="2024-01-01", range_of=lambda _t, i: 1 + (i * 7919 % 13) / 4)

    report = walk_forward(bars, first_month="2024-03")

    assert report.months == 2 and report.last_month == "2024-04"
    month_starts = [pd.Timestamp("2024-03-01", tz="UTC"), pd.Timestamp("2024-04-01", tz="UTC")]
    for kind in ("range", "direction"):
        maxima = [ts for name, ts in seen if name == kind]
        assert len(maxima) == 2
        for latest, start in zip(maxima, month_starts, strict=True):
            assert latest < start
    assert 0 < report.band_coverage <= 1
    assert sum(n for _hit, n in report.direction_buckets.values()) > 1000


def test_gate_thresholds() -> None:
    assert range_gate_passes(_report(9.5, 0.80))
    assert not range_gate_passes(_report(9.6, 0.80))
    assert not range_gate_passes(_report(9.0, 0.74))
    assert not range_gate_passes(_report(9.0, 0.86))


def test_bucket_for() -> None:
    assert bucket_for(0.51) == "<2%"
    assert bucket_for(0.53) == "2-4%"
    assert bucket_for(0.40) == ">=4%"


def test_report_round_trips_json() -> None:
    report = _report(9.0, 0.8)

    assert ValidationReport.from_json(report.to_json()) == report
