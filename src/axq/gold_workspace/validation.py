"""Quarterly walk-forward check: do stated touch probabilities match what then happened?

Each quarter is predicted by a model given only bars from before it. The baseline a horizon has
to beat is the plain frequency of the same move over the last 1000 hours.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from axq.gold_workspace.model import (
    activity_ahead,
    excursions,
    fit_excursion_model,
    recent_volatility,
)

DISTANCES_PCT = (0.1, 0.25, 0.5, 1.0, 1.5)
NAIVE_WINDOW = 1000
RECENT_DAYS = 180
MAX_CALIBRATION_ERROR = 0.03
COVERAGE_BOUNDS = (0.75, 0.85)
EDGES = np.linspace(0, 1, 11)


@dataclass(frozen=True)
class CalibrationRow:
    said: float
    happened: float
    count: int


@dataclass(frozen=True)
class HorizonReport:
    horizon: int
    samples: int
    brier: float
    naive_brier: float
    recent_brier: float
    recent_naive_brier: float
    calibration_error: float
    band_coverage: float
    calibration: list[CalibrationRow]
    through: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text: str) -> HorizonReport:
        raw = json.loads(text)
        raw["calibration"] = [CalibrationRow(**row) for row in raw["calibration"]]
        return cls(**raw)


def calibration_table(said: pd.Series, happened: pd.Series) -> list[CalibrationRow]:
    bucket = np.clip(np.digitize(said, EDGES[1:-1]), 0, 9)
    grouped = pd.DataFrame({"said": said, "happened": happened.astype(float)}).groupby(bucket)
    return [
        CalibrationRow(float(g["said"].mean()), float(g["happened"].mean()), len(g))
        for _, g in grouped
    ]


def gate_problem(report: HorizonReport) -> str | None:
    """Why this horizon must not be shown, or None when every check passes."""
    low, high = COVERAGE_BOUNDS
    if not report.brier <= report.naive_brier:
        return "历史检验没有赢过简单频率"
    if not report.recent_brier <= report.recent_naive_brier:
        return f"最近 {RECENT_DAYS} 天没有赢过简单频率"
    if not report.calibration_error <= MAX_CALIBRATION_ERROR:
        return "说的概率和实际发生的比例偏差太大"
    if not low <= report.band_coverage <= high:
        return "波幅的 80% 区间不准"
    return None


def walk_forward(
    bars: pd.DataFrame, horizon: int, first_quarter: str = "2021-01-01"
) -> HorizonReport:
    bars = bars.reset_index(drop=True)
    stamps = bars["timestamp"]
    volatility = recent_volatility(bars)
    moves = excursions(bars, horizon)
    usable = moves.notna().all(axis=1) & volatility.notna()
    naive = {
        (side, pct): (moves[side] / bars["close"] >= pct / 100)
        .where(moves[side].notna())
        .shift(horizon)
        .astype(float)
        .rolling(NAIVE_WINDOW)
        .mean()
        for side in ("up", "down")
        for pct in DISTANCES_PCT
    }
    calls: list[pd.DataFrame] = []
    inside: list[pd.Series] = []
    starts = pd.date_range(pd.Timestamp(first_quarter, tz="UTC"), stamps.iloc[-1], freq="QS")
    for start in starts:
        test = usable & (stamps >= start) & (stamps < start + pd.DateOffset(months=3))
        if not test.any():
            continue
        model = fit_excursion_model(bars[stamps < start], horizon)
        scale = (volatility * activity_ahead(bars, horizon, model.hour_factor))[test]
        width = moves[test].sum(axis=1)
        low, _, high = model.width_quantiles
        inside.append((width >= low * scale) & (width <= high * scale))
        for (side, pct), frequency in naive.items():
            distance = bars["close"][test] * pct / 100
            said = model.touch_probabilities(side, (distance / scale).to_numpy(dtype=np.float64))
            calls.append(
                pd.DataFrame(
                    {
                        "at": stamps[test],
                        "said": said,
                        "naive": frequency[test],
                        "hit": moves[side][test] >= distance,
                    }
                )
            )
    if not calls:
        raise ValueError("no quarter to validate on")
    graded = pd.concat(calls, ignore_index=True).dropna()
    recent = graded[graded["at"] >= graded["at"].max() - pd.Timedelta(days=RECENT_DAYS)]

    def brier(rows: pd.DataFrame, column: str) -> float:
        return float(((rows[column] - rows["hit"]) ** 2).mean())

    table = calibration_table(graded["said"], graded["hit"])
    error = sum(abs(r.said - r.happened) * r.count for r in table) / len(graded)
    return HorizonReport(
        horizon=horizon,
        samples=len(graded),
        brier=brier(graded, "said"),
        naive_brier=brier(graded, "naive"),
        recent_brier=brier(recent, "said"),
        recent_naive_brier=brier(recent, "naive"),
        calibration_error=error,
        band_coverage=float(pd.concat(inside).mean()),
        calibration=table,
        through=str(graded["at"].max().date()),
    )


__all__ = ["CalibrationRow", "HorizonReport", "calibration_table", "gate_problem", "walk_forward"]
