"""Append-only journal of hourly forecasts and their outcomes.

Rows are only ever appended: a `forecast` row when a candle opens, and a `scored` row once that
candle has closed. Earlier rows are never edited, so the track record cannot be cherry-picked.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

COLUMNS = (
    "kind",
    "candle_open",
    "made_at",
    "open_price",
    "expected",
    "low80",
    "high80",
    "prob_up",
    "actual_open",
    "actual_high",
    "actual_low",
    "actual_close",
)


@dataclass(frozen=True)
class HourlyForecast:
    candle_open: datetime
    made_at: datetime
    open_price: float
    expected: float
    low80: float
    high80: float
    prob_up: float


@dataclass(frozen=True)
class ScoredRow:
    candle_open: datetime
    expected: float
    actual_range: float
    in_band: bool
    called_up: bool
    went_up: bool


@dataclass(frozen=True)
class TrackRecord:
    hours: int
    in_band: float | None
    direction_hit: float | None
    last: ScoredRow | None


class Journal:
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
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            if new:
                writer.writeheader()
            writer.writerow({key: row.get(key, "") for key in COLUMNS})

    def record(self, forecast: HourlyForecast) -> bool:
        key = forecast.candle_open.isoformat()
        if any(r["kind"] == "forecast" and r["candle_open"] == key for r in self._rows()):
            return False
        self._append(
            {
                "kind": "forecast",
                "candle_open": key,
                "made_at": forecast.made_at.isoformat(),
                "open_price": forecast.open_price,
                "expected": forecast.expected,
                "low80": forecast.low80,
                "high80": forecast.high80,
                "prob_up": forecast.prob_up,
            }
        )
        return True

    def score_pending(self, bars: pd.DataFrame) -> int:
        """Score every forecast whose candle is among the completed `bars`."""
        rows = self._rows()
        scored = {r["candle_open"] for r in rows if r["kind"] == "scored"}
        by_open = {pd.Timestamp(ts).isoformat(): i for i, ts in enumerate(bars["timestamp"])}
        count = 0
        for row in rows:
            key = row["candle_open"]
            if row["kind"] != "forecast" or key in scored or key not in by_open:
                continue
            bar = bars.iloc[by_open[key]]
            self._append(
                {
                    "kind": "scored",
                    "candle_open": key,
                    "actual_open": float(bar["open"]),
                    "actual_high": float(bar["high"]),
                    "actual_low": float(bar["low"]),
                    "actual_close": float(bar["close"]),
                }
            )
            scored.add(key)
            count += 1
        return count

    def track_record(self, now: datetime, days: int = 7) -> TrackRecord:
        rows = self._rows()
        forecasts = {r["candle_open"]: r for r in rows if r["kind"] == "forecast"}
        since = now - timedelta(days=days)
        results: list[ScoredRow] = []
        for row in rows:
            if row["kind"] != "scored" or row["candle_open"] not in forecasts:
                continue
            candle_open = datetime.fromisoformat(row["candle_open"])
            if candle_open < since:
                continue
            made = forecasts[row["candle_open"]]
            actual_range = float(row["actual_high"]) - float(row["actual_low"])
            results.append(
                ScoredRow(
                    candle_open=candle_open,
                    expected=float(made["expected"]),
                    actual_range=actual_range,
                    in_band=float(made["low80"]) <= actual_range <= float(made["high80"]),
                    called_up=float(made["prob_up"]) >= 0.5,
                    went_up=float(row["actual_close"]) > float(row["actual_open"]),
                )
            )
        if not results:
            return TrackRecord(hours=0, in_band=None, direction_hit=None, last=None)
        results.sort(key=lambda r: r.candle_open)
        return TrackRecord(
            hours=len(results),
            in_band=sum(r.in_band for r in results) / len(results),
            direction_hit=sum(r.called_up == r.went_up for r in results) / len(results),
            last=results[-1],
        )


__all__ = ["HourlyForecast", "Journal", "ScoredRow", "TrackRecord"]
