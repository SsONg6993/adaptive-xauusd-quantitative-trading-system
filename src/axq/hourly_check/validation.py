"""Walk-forward validation: every number shown must first hold on months the model never saw.

Each test month is predicted by models fitted only on bars strictly before that month.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from axq.hourly_check.models import (
    RANGE_LOOKBACK,
    direction_training_set,
    fit_direction_model,
    fit_range_model,
)

MAX_MAE_VS_NAIVE = 0.95
COVERAGE_BOUNDS = (0.75, 0.85)
BUCKETS = ("<2%", "2-4%", ">=4%")


def bucket_for(prob_up: float) -> str:
    edge = abs(prob_up - 0.5)
    if edge < 0.02:
        return BUCKETS[0]
    if edge < 0.04:
        return BUCKETS[1]
    return BUCKETS[2]


@dataclass(frozen=True)
class ValidationReport:
    range_mae: float
    naive_mae: float
    band_coverage: float
    direction_buckets: dict[str, tuple[float, int]]
    months: int
    last_month: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text: str) -> ValidationReport:
        raw = json.loads(text)
        raw["direction_buckets"] = {
            k: (float(v[0]), int(v[1])) for k, v in raw["direction_buckets"].items()
        }
        return cls(**raw)


def range_gate_passes(report: ValidationReport) -> bool:
    low, high = COVERAGE_BOUNDS
    good_error = report.range_mae <= MAX_MAE_VS_NAIVE * report.naive_mae + 1e-9
    return good_error and low <= report.band_coverage <= high


def walk_forward(bars: pd.DataFrame, first_month: str = "2022-01") -> ValidationReport:
    bars = bars.reset_index(drop=True)
    stamps = bars["timestamp"]
    period = stamps.dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("M")
    last_complete = period.iloc[-1] - 1
    months = pd.period_range(first_month, last_complete, freq="M")
    ranges = (bars["high"] - bars["low"]).astype(float)
    naive = ranges.rolling(RANGE_LOOKBACK).mean().shift(1)
    features, target = direction_training_set(bars)

    errors: list[pd.Series] = []
    naive_errors: list[pd.Series] = []
    inside: list[pd.Series] = []
    calls: list[pd.DataFrame] = []
    for month in months:
        start = month.start_time.tz_localize("UTC")
        train = bars[stamps < start]
        in_month = (period == month) & naive.notna()
        if not in_month.any():
            continue
        range_model = fit_range_model(train)
        factor = stamps[in_month].dt.hour.map(range_model.hour_factor).fillna(1.0)
        expected = naive[in_month] * factor
        actual = ranges[in_month]
        errors.append((actual - expected).abs())
        naive_errors.append((actual - naive[in_month]).abs())
        inside.append(
            (actual >= expected * range_model.band_low)
            & (actual <= expected * range_model.band_high)
        )
        direction_model = fit_direction_model(train)
        test_rows = features.index[period[features.index] == month]
        if len(test_rows):
            prob = direction_model.pipeline.predict_proba(features.loc[test_rows])[:, 1]
            hit = (prob >= 0.5) == (target.loc[test_rows].to_numpy() == 1)
            calls.append(pd.DataFrame({"bucket": [bucket_for(p) for p in prob], "hit": hit}))

    if not errors:
        raise ValueError("no complete test month to validate on")
    graded = pd.concat(calls) if calls else pd.DataFrame({"bucket": [], "hit": []})
    buckets = {
        name: (float(np.mean(group["hit"])), len(group))
        for name, group in graded.groupby("bucket")
    }
    return ValidationReport(
        range_mae=float(pd.concat(errors).mean()),
        naive_mae=float(pd.concat(naive_errors).mean()),
        band_coverage=float(pd.concat(inside).mean()),
        direction_buckets={name: buckets.get(name, (float("nan"), 0)) for name in BUCKETS},
        months=len(errors),
        last_month=str(months[-1]),
    )


__all__ = ["ValidationReport", "bucket_for", "range_gate_passes", "walk_forward"]
