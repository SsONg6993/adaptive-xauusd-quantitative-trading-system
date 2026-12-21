from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from axq.mt5.history_time import (
    BrokerClock,
    broker_epoch_seconds_to_utc,
    broker_epochs_to_utc,
    utc_to_broker_wall,
    verify_broker_clock,
    verify_terminal_clock,
)
from axq.mt5.time_normalization import MT5TimeNormalizationError

ROOT = Path(__file__).parents[1]
NY7 = BrokerClock.parse("new-york+7")


def _server_epoch(wall: str) -> int:
    """MT5 reports broker wall-clock time as if it were a UTC epoch."""
    return int(pd.Timestamp(wall, tz="UTC").timestamp())


def test_new_york_plus_seven_follows_us_daylight_saving() -> None:
    converted = broker_epochs_to_utc(
        pd.Series([_server_epoch("2026-09-08 20:35"), _server_epoch("2026-12-16 23:55")]),
        NY7,
    )

    assert converted.tolist() == [
        pd.Timestamp("2026-09-08 17:35", tz="UTC"),
        pd.Timestamp("2026-12-16 21:55", tz="UTC"),
    ]


def test_broker_midnight_is_new_york_five_pm_in_both_seasons() -> None:
    converted = broker_epochs_to_utc(
        pd.Series([_server_epoch("2026-09-09 00:00"), _server_epoch("2026-12-17 00:00")]),
        NY7,
    )

    assert [stamp.hour for stamp in converted] == [21, 22]
    assert {stamp.tz_convert("America/New_York").hour for stamp in converted} == {17}


@pytest.mark.parametrize("wall", ["2026-11-01 08:30", "2026-03-08 09:30"])
def test_ambiguous_or_missing_transition_hour_fails_closed(wall: str) -> None:
    with pytest.raises(MT5TimeNormalizationError, match="daylight-saving"):
        broker_epochs_to_utc(pd.Series([_server_epoch(wall)]), NY7)


def test_fixed_offset_clock_and_spec_parsing() -> None:
    clock = BrokerClock.parse("utc+2")

    assert broker_epochs_to_utc(pd.Series([_server_epoch("2026-09-08 20:35")]), clock)[
        0
    ] == pd.Timestamp("2026-09-08 18:35", tz="UTC")
    assert BrokerClock.parse("UTC-3").offset_at(datetime(2026, 1, 1, tzinfo=UTC)) == (
        timedelta(hours=-3)
    )
    assert NY7.spec == "new-york+7"
    for bad in ("", "gmt+2", "utc+2.5", "utc+15", "new-york+6"):
        with pytest.raises(ValueError):
            BrokerClock.parse(bad)


def test_utc_request_bounds_become_broker_wall_clock() -> None:
    summer = utc_to_broker_wall(datetime(2026, 9, 8, 17, 35, tzinfo=UTC), NY7)
    winter = utc_to_broker_wall(datetime(2026, 12, 16, 21, 55, tzinfo=UTC), NY7)

    assert summer == datetime(2026, 9, 8, 20, 35, tzinfo=UTC)
    assert winter == datetime(2026, 12, 16, 23, 55, tzinfo=UTC)
    assert broker_epochs_to_utc(pd.Series([int(winter.timestamp())]), NY7)[0] == (
        pd.Timestamp("2026-12-16 21:55", tz="UTC")
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        utc_to_broker_wall(datetime(2026, 1, 1), NY7)


def test_fresh_tick_confirms_clock_and_mismatch_or_stale_tick_fails() -> None:
    observed = datetime(2026, 12, 16, 23, 57, 1, tzinfo=UTC)
    raw_tick = int((observed + timedelta(hours=2, seconds=-1)).timestamp())

    assert verify_broker_clock(NY7, raw_tick_time=raw_tick, observed_at=observed) == (
        timedelta(hours=2)
    )
    with pytest.raises(MT5TimeNormalizationError, match="does not match"):
        verify_broker_clock(
            BrokerClock.parse("utc+3"), raw_tick_time=raw_tick, observed_at=observed
        )
    with pytest.raises(MT5TimeNormalizationError, match="does not match"):
        verify_broker_clock(
            NY7, raw_tick_time=raw_tick - 3_600, observed_at=observed
        )


class _FakeMT5(ModuleType):
    TIMEFRAME_M5 = 5
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388

    def __init__(self, *, tick_offset: timedelta) -> None:
        super().__init__("MetaTrader5")
        self.tick_offset = tick_offset
        self.range_requests: list[tuple[datetime, datetime]] = []

    def initialize(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def shutdown(self) -> None:
        return None

    def last_error(self) -> tuple[int, str]:
        return (0, "ok")

    def symbol_select(self, symbol: str, enable: bool) -> bool:
        return True

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        now = datetime.now(UTC)
        return SimpleNamespace(time=int((now + self.tick_offset).timestamp()))

    def copy_rates_range(
        self, symbol: str, timeframe: int, start: datetime, end: datetime
    ) -> np.ndarray:
        self.range_requests.append((start, end))
        dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8")]
        return np.array(
            [(_server_epoch("2026-12-16 23:50"), 1.0, 2.0, 0.5, 1.5)], dtype=dtype
        )


def _download_module() -> Any:
    spec = importlib.util.spec_from_file_location("download_mt5", ROOT / "data/download_mt5.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _expected_offset_now() -> timedelta:
    return NY7.offset_at(datetime.now(UTC))


def test_download_requests_broker_wall_clock_and_writes_true_utc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeMT5(tick_offset=_expected_offset_now())
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    download = _download_module().download

    frame = download(
        "XAUUSD",
        "M5",
        datetime(2026, 12, 16, 21, 0, tzinfo=UTC),
        datetime(2026, 12, 16, 22, 0, tzinfo=UTC),
        clock=NY7,
    )

    assert fake.range_requests == [
        (datetime(2026, 12, 16, 23, 0, tzinfo=UTC), datetime(2026, 12, 17, 0, 0, tzinfo=UTC))
    ]
    assert frame["timestamp"].tolist() == [pd.Timestamp("2026-12-16 21:50", tz="UTC")]


def test_download_refuses_when_live_tick_contradicts_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeMT5(tick_offset=_expected_offset_now() + timedelta(hours=1))
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    monkeypatch.setattr("axq.mt5.history_time.TERMINAL_SYNC_WAIT", timedelta(0))
    download = _download_module().download
    start = datetime(2026, 12, 16, 21, 0, tzinfo=UTC)
    end = datetime(2026, 12, 16, 22, 0, tzinfo=UTC)

    with pytest.raises(MT5TimeNormalizationError, match="does not match"):
        download("XAUUSD", "M5", start, end, clock=NY7)
    assert fake.range_requests == []
    frame = download("XAUUSD", "M5", start, end, clock=NY7, verify_clock=False)
    assert frame["timestamp"].tolist() == [pd.Timestamp("2026-12-16 21:50", tz="UTC")]


def _script_module(relative: str) -> Any:
    name = f"_script_{Path(relative).stem}"
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Pydantic resolves postponed annotations through sys.modules.
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(name, None)
    return module


def test_history_build_config_carries_a_validated_broker_clock() -> None:
    config_type = _script_module("data/build_mt5_dataset.py").HistoryBuildConfig
    base = {"lookback_days": 1, "timeframes": ["M5"], "raw_output_root": "x"}

    assert config_type.model_validate(base).broker_clock == "new-york+7"
    assert config_type.model_validate(base | {"broker_clock": "UTC+2"}).broker_clock == "utc+2"
    with pytest.raises(ValueError):
        config_type.model_validate(base | {"broker_clock": "server"})


class _FakeInspectMT5(_FakeMT5):
    def symbols_get(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(name="XAUUSD")]

    def symbol_info(self, symbol: str) -> None:
        return None

    def copy_rates_from_pos(
        self, symbol: str, timeframe: int, start: int, count: int
    ) -> np.ndarray:
        return self.copy_rates_range(symbol, timeframe, datetime.now(UTC), datetime.now(UTC))


def test_inspect_reports_true_utc_bar_times(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = _FakeInspectMT5(tick_offset=_expected_offset_now())
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    monkeypatch.setattr(sys, "argv", ["inspect_mt5_history.py", "--bars", "1"])

    _script_module("data/inspect_mt5_history.py").main()

    output = capsys.readouterr().out
    assert '"broker_clock": "new-york+7"' in output
    assert "2026-12-16T21:50" in output
    assert "2026-12-16T23:50" not in output


class _SyncingMT5(_FakeMT5):
    """Freshly launched terminal: cached stale ticks until it syncs with the server."""

    def __init__(self, *, stale_reads: int) -> None:
        super().__init__(tick_offset=_expected_offset_now())
        self.stale_reads = stale_reads

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        tick = super().symbol_info_tick(symbol)
        if self.stale_reads > 0:
            self.stale_reads -= 1
            return SimpleNamespace(time=tick.time - 40_000)
        return tick


def test_clock_check_waits_for_a_freshly_launched_terminal_to_sync() -> None:
    sleeps: list[float] = []

    offset = verify_terminal_clock(
        _SyncingMT5(stale_reads=3), "XAUUSD", NY7, wait=timedelta(seconds=30), sleep=sleeps.append
    )

    assert offset == _expected_offset_now()
    assert sleeps == [1.0, 1.0, 1.0]
    with pytest.raises(MT5TimeNormalizationError, match="does not match"):
        verify_terminal_clock(
            _SyncingMT5(stale_reads=1), "XAUUSD", NY7, wait=timedelta(0), sleep=sleeps.append
        )


def test_single_broker_epoch_converts_to_true_utc_in_both_seasons() -> None:
    summer = broker_epoch_seconds_to_utc(
        pd.Timestamp("2026-09-08 20:35:10.250", tz="UTC").timestamp(), NY7
    )
    winter = broker_epoch_seconds_to_utc(_server_epoch("2026-12-16 23:55"), NY7)
    fixed = broker_epoch_seconds_to_utc(
        _server_epoch("2026-09-08 20:35"), BrokerClock.parse("utc+2")
    )

    assert summer == datetime(2026, 9, 8, 17, 35, 10, 250_000, tzinfo=UTC)
    assert winter == datetime(2026, 12, 16, 21, 55, tzinfo=UTC)
    assert fixed == datetime(2026, 9, 8, 18, 35, tzinfo=UTC)


def test_single_broker_epoch_in_transition_hour_or_non_positive_fails_closed() -> None:
    with pytest.raises(MT5TimeNormalizationError, match="daylight-saving"):
        broker_epoch_seconds_to_utc(_server_epoch("2026-11-01 08:30"), NY7)
    with pytest.raises(MT5TimeNormalizationError, match="daylight-saving"):
        broker_epoch_seconds_to_utc(_server_epoch("2026-03-08 09:30"), NY7)
    with pytest.raises(MT5TimeNormalizationError, match="positive"):
        broker_epoch_seconds_to_utc(0, NY7)
