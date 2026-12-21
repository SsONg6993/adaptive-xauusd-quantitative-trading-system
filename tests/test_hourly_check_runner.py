from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from axq.hourly_check import runner as runner_module
from axq.hourly_check.feed import scheduled_open
from axq.hourly_check.journal import Journal
from axq.hourly_check.levels import Level
from axq.hourly_check.render import format_levels
from axq.hourly_check.runner import ALLOWED_MT5_CALLS, HourlyCheckRunner
from tests.hourly_check_support import BARS, LAST_OPEN, FakeMT5


def _runner(
    tmp_path: Path, fake: FakeMT5, sleeps: list[float] | None = None
) -> HourlyCheckRunner:
    return HourlyCheckRunner(
        fake,
        Journal(tmp_path / "journal.csv"),
        tmp_path,
        history_start=datetime(2021, 10, 1, tzinfo=UTC),
        first_month="2022-01",
        sleep=(sleeps if sleeps is not None else []).append,
    )


def test_renders_full_check_when_candle_forming(tmp_path: Path) -> None:
    screen = _runner(tmp_path, FakeMT5()).step(LAST_OPEN + timedelta(minutes=20))

    for part in ("预计波幅", "方向", "关键价位", "往绩", "07:00–08:00"):
        assert part in screen
    assert "买" not in screen and "卖" not in screen
    journal = pd.read_csv(tmp_path / "journal.csv")
    assert list(journal.kind) == ["forecast"]
    assert (tmp_path / "validation.json").exists()


def test_closed_market_status(tmp_path: Path) -> None:
    # Wed 21:30 UTC = 17:30 New York: the daily break.
    sleeps: list[float] = []
    screen = _runner(tmp_path, FakeMT5(), sleeps).step(LAST_OPEN + timedelta(hours=22.5))

    assert "休市中" in screen
    assert sleeps == []
    assert "预计波幅" not in screen


def test_runner_reports_connection_failure(tmp_path: Path) -> None:
    screen = _runner(tmp_path, FakeMT5(connects=False)).step(LAST_OPEN + timedelta(minutes=5))

    assert "MT5 未连接" in screen
    assert "IPC initialize failed" in screen


def test_failed_gate_hides_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner_module, "range_gate_passes", lambda _report: False)

    screen = _runner(tmp_path, FakeMT5()).step(LAST_OPEN + timedelta(minutes=20))

    assert "未通过检验，暂不显示" in screen
    assert "方向" in screen


def test_runner_only_calls_market_data_api(tmp_path: Path) -> None:
    fake = FakeMT5()
    runner = _runner(tmp_path, fake)
    runner.step(LAST_OPEN + timedelta(minutes=20))
    runner.step(LAST_OPEN + timedelta(minutes=50))
    runner.close()

    assert fake.accessed <= ALLOWED_MT5_CALLS
    assert {"copy_rates_range", "symbol_info_tick"} <= fake.accessed


@pytest.mark.parametrize(
    ("new_york", "is_open"),
    [
        ("2026-12-18 16:59", True),  # Friday, last minute
        ("2026-12-18 17:00", False),
        ("2026-12-19 12:00", False),  # Saturday
        ("2026-12-20 17:59", False),  # Sunday, before the open
        ("2026-12-20 18:00", True),
        ("2026-12-21 17:30", False),  # daily break
        ("2026-07-21 18:00", True),  # summer time
    ],
)
def test_market_schedule(new_york: str, is_open: bool) -> None:
    at = pd.Timestamp(new_york, tz="America/New_York").to_pydatetime()

    assert scheduled_open(at) is is_open


def test_freshly_launched_terminal_is_waited_for_not_called_closed(tmp_path: Path) -> None:
    sleeps: list[float] = []
    runner = _runner(tmp_path, FakeMT5(stale_reads=3), sleeps)

    screen = runner.step(LAST_OPEN + timedelta(minutes=20))

    assert "预计波幅" in screen and "休市中" not in screen
    assert len(sleeps) == 3
    assert runner.feed.history is not None and len(runner.feed.history) == len(BARS)


def test_unsynced_terminal_is_reported_as_unsynced(tmp_path: Path) -> None:
    sleeps: list[float] = []
    runner = _runner(tmp_path, FakeMT5(stale_reads=10_000), sleeps)

    screen = runner.step(LAST_OPEN + timedelta(minutes=20))
    waited = len(sleeps)
    runner.step(LAST_OPEN + timedelta(minutes=21))

    assert "还没有最新行情" in screen and "休市中" not in screen
    assert "预计波幅" not in screen
    assert waited > 0 and len(sleeps) == waited  # waits once per connection, then just polls


def test_long_pause_leaves_no_hole_in_history(tmp_path: Path) -> None:
    runner = _runner(tmp_path, FakeMT5())
    runner.step(LAST_OPEN - timedelta(days=14) + timedelta(minutes=20))

    runner.step(LAST_OPEN + timedelta(minutes=20))

    assert runner.feed.history is not None and len(runner.feed.history) == len(BARS)


def test_stale_quote_mid_candle_hides_numbers(tmp_path: Path) -> None:
    fake = FakeMT5()
    runner = _runner(tmp_path, fake)
    assert "预计波幅" in runner.step(LAST_OPEN + timedelta(minutes=5))

    fake.tick_age = timedelta(minutes=30)
    screen = runner.step(LAST_OPEN + timedelta(minutes=35))

    assert "预计波幅" not in screen and "现价" not in screen
    assert "报价不是最新的" in screen


def test_round_numbers_never_crowd_out_highs_and_lows() -> None:
    below = [
        Level(3630.0, "整数"), Level(3627.95, "昨日低"), Level(3620.0, "整数"),
        Level(3612.91, "今日低"), Level(3610.0, "整数"),
    ]

    assert format_levels(below) == (
        "3630（整数）  3627.95（昨日低）  3620（整数）  3612.91（今日低）"
    )
    assert format_levels([]) == "附近没有"
