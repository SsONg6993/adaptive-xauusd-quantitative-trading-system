from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from axq.gold_workspace import service as service_module
from axq.gold_workspace.service import GoldWorkspace, probability_text
from axq.hourly_check.feed import ALLOWED_MT5_CALLS, MarketUnavailable
from tests.hourly_check_support import LAST_OPEN, FakeMT5

NOW = LAST_OPEN + timedelta(minutes=20)


def _workspace(tmp_path: Path, fake: FakeMT5) -> GoldWorkspace:
    return GoldWorkspace(
        fake,
        tmp_path,
        history_start=datetime(2021, 10, 1, tzinfo=UTC),
        first_quarter="2022-01-01",
        sleep=lambda _s: None,
    )


@pytest.fixture
def open_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module, "gate_problem", lambda _report: None)


@pytest.mark.usefixtures("open_gate")
def test_snapshot_has_probabilities_levels_and_ranges(tmp_path: Path) -> None:
    fake = FakeMT5()
    snapshot = _workspace(tmp_path, fake).snapshot(NOW)

    assert [v.horizon for v in snapshot.horizons] == [1, 4, 23]
    near = snapshot.touch(snapshot.price + 1)
    far = snapshot.touch(snapshot.price + 6)
    assert all(n is not None and f is not None and n > f for n, f in zip(near, far, strict=True))
    assert far[0] is not None and far[2] is not None and far[0] < far[2]  # longer reaches farther
    assert snapshot.levels == sorted(snapshot.levels, key=lambda lv: -lv.price)
    assert any(lv.price > snapshot.price for lv in snapshot.levels)
    assert any(lv.price < snapshot.price for lv in snapshot.levels)
    assert fake.accessed <= ALLOWED_MT5_CALLS


@pytest.mark.usefixtures("open_gate")
def test_each_candle_is_recorded_once_with_the_validated_setup(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path, FakeMT5())
    workspace.snapshot(NOW)
    workspace.snapshot(NOW + timedelta(minutes=5))

    with (tmp_path / "journal.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [r["horizon"] for r in rows] == ["1", "4", "23"]
    assert {r["candle_open"] for r in rows} == {LAST_OPEN.isoformat()}


def test_failed_gate_hides_only_that_horizon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def gate(report: Any) -> str | None:
        return "不准" if report.horizon == 4 else None

    monkeypatch.setattr(service_module, "gate_problem", gate)
    snapshot = _workspace(tmp_path, FakeMT5()).snapshot(NOW)

    touch = snapshot.touch(snapshot.price + 2)
    assert touch[0] is not None and touch[1] is None and touch[2] is not None
    assert [v.width is None for v in snapshot.horizons] == [False, True, False]


def test_closed_market_gives_a_reason_not_numbers(tmp_path: Path) -> None:
    with pytest.raises(MarketUnavailable, match="休市中"):
        _workspace(tmp_path, FakeMT5()).snapshot(LAST_OPEN + timedelta(hours=22.5))


def test_probability_text_never_claims_certainty() -> None:
    assert [probability_text(p) for p in (0.0, 0.004, 0.256, 0.997, 1.0, None)] == [
        "不到 1%", "不到 1%", "26%", "超过 99%", "超过 99%", "暂不显示"
    ]
