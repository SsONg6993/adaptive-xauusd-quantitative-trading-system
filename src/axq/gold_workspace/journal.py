"""Append-only journal of touch forecasts at distances fixed in advance, and their outcomes.

One forecast per candle and horizon, anchored at the last completed close: the same setup the
walk-forward check uses. Rows are only appended, so results cannot be cherry-picked afterwards.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from axq.gold_workspace.validation import CalibrationRow, calibration_table

STEPS_PCT = (0.25, 0.5, 1.0, -0.25, -0.5, -1.0)
WINDOW_DAYS = 30
COLUMNS = (
    "kind", "candle_open", "horizon", "made_at", "anchor", "low80", "high80",
    *(f"p{step:+g}" for step in STEPS_PCT),
    "actual_up", "actual_down",
)  # fmt: skip


@dataclass(frozen=True)
class Forecast:
    candle_open: datetime
    horizon: int
    made_at: datetime
    anchor: float
    low80: float
    high80: float
    probabilities: dict[float, float]


@dataclass(frozen=True)
class HorizonRecord:
    horizon: int
    forecasts: int
    in_band: float


@dataclass(frozen=True)
class TrackRecord:
    horizons: list[HorizonRecord]
    calibration: list[CalibrationRow]


class ForecastJournal:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _rows(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        with self.path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def _append(self, row: dict[str, object]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        with self.path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, restval="")
            if new:
                writer.writeheader()
            writer.writerow(row)

    def record(self, forecast: Forecast) -> bool:
        key = (forecast.candle_open.isoformat(), str(forecast.horizon))
        if any(
            r["kind"] == "forecast" and (r["candle_open"], r["horizon"]) == key
            for r in self._rows()
        ):
            return False
        self._append(
            {
                "kind": "forecast",
                "candle_open": key[0],
                "horizon": key[1],
                "made_at": forecast.made_at.isoformat(),
                "anchor": forecast.anchor,
                "low80": forecast.low80,
                "high80": forecast.high80,
            }
            | {f"p{step:+g}": forecast.probabilities[step] for step in STEPS_PCT}
        )
        return True

    def score_pending(self, completed: pd.DataFrame) -> int:
        """Score forecasts whose full horizon of trading hours has closed."""
        rows = self._rows()
        done = {(r["candle_open"], r["horizon"]) for r in rows if r["kind"] == "scored"}
        count = 0
        for row in rows:
            key = (row["candle_open"], row["horizon"])
            if row["kind"] != "forecast" or key in done:
                continue
            opened, horizon = pd.Timestamp(row["candle_open"]), int(row["horizon"])
            first = int(completed["timestamp"].searchsorted(opened))
            window = completed.iloc[first : first + horizon]
            if len(window) < horizon or window["timestamp"].iloc[0] != opened:
                continue
            anchor = float(row["anchor"])
            self._append(
                {
                    "kind": "scored",
                    "candle_open": key[0],
                    "horizon": key[1],
                    "actual_up": float(window["high"].max()) - anchor,
                    "actual_down": anchor - float(window["low"].min()),
                }
            )
            count += 1
        return count

    def track_record(self, now: datetime, days: int = WINDOW_DAYS) -> TrackRecord:
        rows = self._rows()
        made = {(r["candle_open"], r["horizon"]): r for r in rows if r["kind"] == "forecast"}
        since = now - timedelta(days=days)
        bands: dict[int, list[bool]] = {}
        said: list[float] = []
        happened: list[bool] = []
        for row in rows:
            forecast = made.get((row["candle_open"], row["horizon"]))
            if row["kind"] != "scored" or forecast is None:
                continue
            if datetime.fromisoformat(row["candle_open"]) < since:
                continue
            up, down = float(row["actual_up"]), float(row["actual_down"])
            in_band = float(forecast["low80"]) <= up + down <= float(forecast["high80"])
            bands.setdefault(int(row["horizon"]), []).append(in_band)
            for step in STEPS_PCT:
                said.append(float(forecast[f"p{step:+g}"]))
                reached = up if step > 0 else down
                happened.append(reached >= float(forecast["anchor"]) * abs(step) / 100)
        return TrackRecord(
            horizons=[HorizonRecord(h, len(v), sum(v) / len(v)) for h, v in sorted(bands.items())],
            calibration=calibration_table(pd.Series(said), pd.Series(happened)) if said else [],
        )


__all__ = ["STEPS_PCT", "Forecast", "ForecastJournal", "HorizonRecord", "TrackRecord"]
