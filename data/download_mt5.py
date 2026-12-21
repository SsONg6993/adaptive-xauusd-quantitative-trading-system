"""Download bounded historical bars from a locally running MetaTrader 5 terminal."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd

from axq.mt5.history_time import (
    DEFAULT_BROKER_CLOCK,
    BrokerClock,
    rates_to_utc_frame,
    utc_to_broker_wall,
    verify_terminal_clock,
)


def _utc(value: str) -> datetime:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        raise argparse.ArgumentTypeError("timestamps must include a timezone, preferably Z/UTC")
    return timestamp.tz_convert("UTC").to_pydatetime()


def download(
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    *,
    clock: BrokerClock,
    verify_clock: bool = True,
) -> pd.DataFrame:
    """Return bars opened in [start, end) UTC; `timestamp` is the true UTC bar open."""
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:
        raise RuntimeError("Install the Windows-only MetaTrader5 package") from exc
    mapping = {
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
    }
    if timeframe not in mapping:
        raise ValueError(f"Unsupported timeframe {timeframe}")
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    try:
        if not mt5.symbol_select(symbol, True):
            raise RuntimeError(f"Symbol unavailable: {symbol}; error={mt5.last_error()}")
        if verify_clock:
            verify_terminal_clock(mt5, symbol, clock)
        # MT5 compares range bounds with broker wall-clock bar times.
        rates = mt5.copy_rates_range(
            symbol,
            mapping[timeframe],
            utc_to_broker_wall(start, clock),
            utc_to_broker_wall(end, clock),
        )
        if rates is None:
            raise RuntimeError(f"MT5 download failed: {mt5.last_error()}")
        return rates_to_utc_frame(rates, clock)
    finally:
        mt5.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--timeframe", choices=("M5", "M15", "H1", "H4"), required=True)
    parser.add_argument("--start", type=_utc, required=True)
    parser.add_argument("--end", type=_utc, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--broker-clock",
        default=DEFAULT_BROKER_CLOCK,
        help="broker server clock: 'new-york+7' (default) or a fixed offset such as 'utc+2'",
    )
    parser.add_argument(
        "--allow-unverified-clock",
        action="store_true",
        help="skip checking the clock against a fresh tick (needed while the market is closed)",
    )
    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--start must precede --end")
    clock = BrokerClock.parse(args.broker_clock)
    frame = download(
        args.symbol,
        args.timeframe,
        args.start,
        args.end,
        clock=clock,
        verify_clock=not args.allow_unverified_clock,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False)
    print(f"wrote {len(frame)} rows (UTC, broker clock {clock.spec}) to {args.output}")


if __name__ == "__main__":
    main()
