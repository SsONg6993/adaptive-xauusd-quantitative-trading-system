from __future__ import annotations

import pandas as pd
import pytest

from axq.hourly_check.levels import key_levels
from axq.hourly_check.models import fit_direction_model, fit_range_model
from tests.hourly_check_support import make_bars


def test_range_forecast_scales_with_recent_volatility() -> None:
    n = 1200
    bars = make_bars(n, range_of=lambda _t, i: 4.0 if i >= n - 24 else 2.0)
    model = fit_range_model(bars.iloc[: n - 24])
    candle = bars.timestamp.iloc[-1] + pd.Timedelta(hours=1)

    before = model.forecast(bars.iloc[: n - 24], candle).expected
    after = model.forecast(bars, candle).expected

    assert after / before == pytest.approx(2.0, rel=0.10)


def test_forecast_uses_forming_candle_hour() -> None:
    bars = make_bars(2000, range_of=lambda t, _i: 6.0 if t.hour == 13 else 2.0)
    bars = bars[bars.timestamp.dt.dayofweek < 5]
    history = bars[bars.timestamp <= pd.Timestamp("2024-03-01 20:00", tz="UTC")]  # a Friday
    model = fit_range_model(history)

    at_13 = model.forecast(history, pd.Timestamp("2024-03-04 13:00", tz="UTC"))
    at_03 = model.forecast(history, pd.Timestamp("2024-03-04 03:00", tz="UTC"))

    assert at_13.expected > 2 * at_03.expected


def test_band_brackets_expected() -> None:
    bars = make_bars(1500, range_of=lambda _t, i: 1.0 + (i * 7919 % 13) / 4)
    forecast = fit_range_model(bars).forecast(bars, bars.timestamp.iloc[-1] + pd.Timedelta("1h"))

    assert forecast.low80 < forecast.expected < forecast.high80


def test_vs_typical_is_one_for_ordinary_hour() -> None:
    bars = make_bars(1500)
    forecast = fit_range_model(bars).forecast(bars, bars.timestamp.iloc[-1] + pd.Timedelta("1h"))

    assert forecast.vs_typical == pytest.approx(1.0, abs=0.05)


def test_prob_up_is_probability() -> None:
    bars = make_bars(1500, range_of=lambda _t, i: 1.0 + (i * 7919 % 13) / 4)
    p = fit_direction_model(bars).prob_up(bars)

    assert 0.0 <= p <= 1.0


def test_key_levels_include_today_yesterday_and_round_numbers() -> None:
    # Winter: broker day rolls at 22:00 UTC (17:00 New York).
    bars = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2026-12-15 21:00", "2026-12-15 22:00", "2026-12-16 12:00", "2026-12-16 21:00",
                 "2026-12-16 22:00", "2026-12-17 05:00"],
                utc=True,
            ),
            "open": [3600.0, 3640.0, 3650.0, 3655.0, 3660.0, 3668.0],
            "high": [3610.0, 3646.0, 3706.1, 3660.0, 3672.0, 3698.8],
            "low": [3590.0, 3642.0, 3641.2, 3650.0, 3653.0, 3662.0],
            "close": [3605.0, 3644.0, 3655.0, 3658.0, 3668.0, 3673.0],
        }
    )

    above, below = key_levels(bars, price=3673.9, half_width=40.0)

    assert [(lv.price, lv.label) for lv in above] == [
        (3680.0, "整数"), (3690.0, "整数"), (3698.8, "今日高"), (3700.0, "整数"),
        (3706.1, "昨日高"), (3710.0, "整数"),
    ]
    assert [(lv.price, lv.label) for lv in below] == [
        (3670.0, "整数"), (3660.0, "整数"), (3653.0, "今日低"), (3650.0, "整数"),
        (3641.2, "昨日低"), (3640.0, "整数"),
    ]
