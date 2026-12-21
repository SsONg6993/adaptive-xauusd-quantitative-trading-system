from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from axq.gold_workspace.journal import STEPS_PCT, Forecast, ForecastJournal

T0 = datetime(2026, 12, 17, 10, tzinfo=UTC)
PROBABILITIES = dict(zip(STEPS_PCT, (0.8, 0.5, 0.1, 0.8, 0.5, 0.1), strict=True))


def _forecast(hour: int, horizon: int = 2) -> Forecast:
    opened = T0 + timedelta(hours=hour)
    return Forecast(opened, horizon, opened + timedelta(seconds=30), 4000.0, 10.0, 40.0,
                    PROBABILITIES)


def _bars(*rows: tuple[int, float, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime([T0 + timedelta(hours=h) for h, _, _ in rows], utc=True),
            "high": [hi for _, hi, _ in rows],
            "low": [lo for _, _, lo in rows],
        }
    )


def test_steps_are_fixed_in_advance() -> None:
    assert STEPS_PCT == (0.25, 0.5, 1.0, -0.25, -0.5, -1.0)


def test_recorded_once_per_candle_and_horizon(tmp_path: Path) -> None:
    journal = ForecastJournal(tmp_path / "j.csv")

    assert journal.record(_forecast(0)) is True
    assert ForecastJournal(tmp_path / "j.csv").record(_forecast(0)) is False
    assert journal.record(_forecast(0, horizon=4)) is True


def test_scored_only_after_the_whole_horizon_has_closed(tmp_path: Path) -> None:
    journal = ForecastJournal(tmp_path / "j.csv")
    journal.record(_forecast(0))

    assert journal.score_pending(_bars((-1, 4100, 3900), (0, 4012, 3995))) == 0
    # A closed-market gap does not count towards the two trading hours.
    bars = _bars((-1, 4100, 3900), (0, 4012, 3995), (5, 4008, 3985))
    assert journal.score_pending(bars) == 1
    assert journal.score_pending(bars) == 0

    record = journal.track_record(T0 + timedelta(days=1))
    # Up 12 (0.3%), down 15 (0.375%): both 0.25% steps hit, nothing farther; width 27 in band.
    assert [(r.horizon, r.forecasts, r.in_band) for r in record.horizons] == [(2, 1, 1.0)]
    assert [(round(r.said, 2), r.happened, r.count) for r in record.calibration] == [
        (0.1, 0.0, 2), (0.5, 0.0, 2), (0.8, 1.0, 2)
    ]


def test_old_forecasts_leave_the_window_and_rows_are_append_only(tmp_path: Path) -> None:
    path = tmp_path / "j.csv"
    journal = ForecastJournal(path)
    journal.record(_forecast(0, horizon=1))
    before = path.read_bytes()
    journal.score_pending(_bars((0, 4012, 3995)))

    assert path.read_bytes().startswith(before)
    assert journal.track_record(T0 + timedelta(days=31)).horizons == []
    assert ForecastJournal(tmp_path / "none.csv").track_record(T0).calibration == []
