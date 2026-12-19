from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from axq.hourly_check.journal import HourlyForecast, Journal

T0 = datetime(2026, 12, 17, 10, tzinfo=UTC)


def _forecast(hours_after: int, prob_up: float = 0.52) -> HourlyForecast:
    candle = T0 + timedelta(hours=hours_after)
    return HourlyForecast(
        candle_open=candle,
        made_at=candle + timedelta(seconds=40),
        open_price=3660.0,
        expected=6.0,
        low80=3.0,
        high80=11.0,
        prob_up=prob_up,
    )


def _bars(*rows: tuple[int, float, float, float, float]) -> pd.DataFrame:
    return pd.DataFrame(
        [(T0 + timedelta(hours=h), o, hi, lo, c) for h, o, hi, lo, c in rows],
        columns=["timestamp", "open", "high", "low", "close"],
    ).assign(timestamp=lambda d: pd.to_datetime(d.timestamp, utc=True))


def test_journal_forecast_is_idempotent_per_candle(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "journal.csv")

    assert journal.record(_forecast(0)) is True
    assert Journal(tmp_path / "journal.csv").record(_forecast(0)) is False
    assert journal.record(_forecast(1)) is True


def test_score_pending_scores_backlog(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "journal.csv")
    for h in (0, 1, 2):
        journal.record(_forecast(h))
    bars = _bars((0, 3660, 3668, 3659, 3666), (1, 3666, 3667, 3640, 3645))

    assert journal.score_pending(bars) == 2
    assert journal.score_pending(bars) == 0


def test_track_record_counts_last_seven_days_only(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "journal.csv")
    journal.record(_forecast(-24 * 8, prob_up=0.6))
    journal.record(_forecast(0, prob_up=0.6))
    journal.record(_forecast(1, prob_up=0.6))
    bars = _bars(
        (-24 * 8, 3600, 3601, 3599, 3600.5),
        (0, 3660, 3668, 3659, 3666),  # range 9: inside 3-11, went up, called up
        (1, 3666, 3667, 3640, 3645),  # range 27: outside, went down, called up
    )
    journal.score_pending(bars)

    record = journal.track_record(T0 + timedelta(hours=2), days=7)

    assert record.hours == 2
    assert record.in_band == 0.5
    assert record.direction_hit == 0.5
    assert record.last is not None
    assert record.last.candle_open == T0 + timedelta(hours=1)
    assert record.last.actual_range == 27.0
    assert (record.last.in_band, record.last.called_up, record.last.went_up) == (
        False, True, False
    )


def test_empty_track_record(tmp_path: Path) -> None:
    record = Journal(tmp_path / "journal.csv").track_record(T0)

    assert record.hours == 0
    assert (record.in_band, record.direction_hit, record.last) == (None, None, None)


def test_existing_rows_are_never_rewritten(tmp_path: Path) -> None:
    path = tmp_path / "journal.csv"
    journal = Journal(path)
    journal.record(_forecast(0))
    before = path.read_bytes()

    journal.record(_forecast(1))
    journal.score_pending(_bars((0, 3660, 3668, 3659, 3666)))

    assert path.read_bytes().startswith(before)
