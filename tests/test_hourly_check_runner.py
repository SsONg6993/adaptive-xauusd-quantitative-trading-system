from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from axq.hourly_check import runner as runner_module
from axq.hourly_check.journal import Journal
from axq.hourly_check.runner import ALLOWED_MT5_CALLS, HourlyCheckRunner
from axq.mt5.history_time import BrokerClock, utc_to_broker_wall
from tests.hourly_check_support import make_bars

NY7 = BrokerClock.parse("new-york+7")
_ALL = make_bars(
    24 * 166, start="2021-10-01", range_of=lambda _t, i: 1.5 + (i * 7919 % 13) / 4
)
# Weekdays only, like the real market (also avoids the Sunday DST transition hours).
BARS = _ALL[_ALL.timestamp.dt.dayofweek < 5].reset_index(drop=True)
LAST_OPEN = BARS.timestamp.iloc[-1].to_pydatetime()  # Tue 2022-03-15 23:00 UTC = 07:00 MYT


class _FakeMT5:
    TIMEFRAME_H1 = 16385

    def __init__(self, *, connects: bool = True) -> None:
        object.__setattr__(self, "accessed", set())
        object.__setattr__(self, "connects", connects)

    def __getattribute__(self, name: str) -> Any:
        if not name.startswith("_") and name not in {"accessed", "connects"}:
            object.__getattribute__(self, "accessed").add(name)
        return object.__getattribute__(self, name)

    def initialize(self, **kwargs: Any) -> bool:
        return bool(self.connects)

    def shutdown(self) -> None:
        return None

    def last_error(self) -> tuple[int, str]:
        return (-10003, "IPC initialize failed")

    def symbol_select(self, symbol: str, enable: bool) -> bool:
        return True

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        wall = utc_to_broker_wall(datetime.now(UTC), NY7)
        return SimpleNamespace(time=int(wall.timestamp()), bid=3000.0)

    def copy_rates_range(
        self, symbol: str, timeframe: int, start: datetime, end: datetime
    ) -> np.ndarray:
        epochs = np.array(
            [int(utc_to_broker_wall(t.to_pydatetime(), NY7).timestamp()) for t in BARS.timestamp]
        )
        keep = (epochs >= start.timestamp()) & (epochs <= end.timestamp())
        dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8")]
        rows = BARS[keep]
        return np.array(
            list(zip(epochs[keep], rows.open, rows.high, rows.low, rows.close, strict=True)),
            dtype=dtype,
        )


def _runner(tmp_path: Path, fake: _FakeMT5) -> HourlyCheckRunner:
    return HourlyCheckRunner(
        fake,
        Journal(tmp_path / "journal.csv"),
        tmp_path,
        history_start=datetime(2021, 10, 1, tzinfo=UTC),
        first_month="2022-01",
    )


def test_renders_full_check_when_candle_forming(tmp_path: Path) -> None:
    screen = _runner(tmp_path, _FakeMT5()).step(LAST_OPEN + timedelta(minutes=20))

    for part in ("预计波幅", "方向", "关键价位", "往绩", "07:00–08:00"):
        assert part in screen
    assert "买" not in screen and "卖" not in screen
    journal = pd.read_csv(tmp_path / "journal.csv")
    assert list(journal.kind) == ["forecast"]
    assert (tmp_path / "validation.json").exists()


def test_closed_market_status(tmp_path: Path) -> None:
    screen = _runner(tmp_path, _FakeMT5()).step(LAST_OPEN + timedelta(hours=3))

    assert "休市中" in screen
    assert "预计波幅" not in screen


def test_runner_reports_connection_failure(tmp_path: Path) -> None:
    screen = _runner(tmp_path, _FakeMT5(connects=False)).step(LAST_OPEN + timedelta(minutes=5))

    assert "MT5 未连接" in screen
    assert "IPC initialize failed" in screen


def test_failed_gate_hides_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner_module, "range_gate_passes", lambda _report: False)

    screen = _runner(tmp_path, _FakeMT5()).step(LAST_OPEN + timedelta(minutes=20))

    assert "未通过检验，暂不显示" in screen
    assert "方向" in screen


def test_runner_only_calls_market_data_api(tmp_path: Path) -> None:
    fake = _FakeMT5()
    runner = _runner(tmp_path, fake)
    runner.step(LAST_OPEN + timedelta(minutes=20))
    runner.step(LAST_OPEN + timedelta(minutes=50))
    runner.close()

    assert fake.accessed <= ALLOWED_MT5_CALLS
    assert {"copy_rates_range", "symbol_info_tick"} <= fake.accessed
