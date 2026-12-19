"""Hourly check console: shows the XAUUSD H1 candle that is forming and refreshes every 30 s.

Read-only: market data only, no account access and no orders.

    python scripts/hourly_check.py            # keep the window updating
    python scripts/hourly_check.py --once     # print one screen and exit
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

POLL_SECONDS = 30


def main(argv: list[str] | None = None) -> int:
    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root / "src"))
    from axq.hourly_check.journal import Journal
    from axq.hourly_check.runner import HourlyCheckRunner

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--terminal", default=os.environ.get("AXQ_MT5_TERMINAL"),
                        help="terminal64.exe to attach to (default: the running/last-used one)")
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--runtime-dir", type=Path,
                        default=project_root / "runtime" / "hourly-check")
    parser.add_argument("--once", action="store_true", help="print one screen and exit")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    import MetaTrader5 as mt5

    runner = HourlyCheckRunner(
        mt5,
        Journal(args.runtime_dir / "journal.csv"),
        args.runtime_dir,
        symbol=args.symbol,
        terminal=args.terminal,
    )
    try:
        while True:
            screen = runner.step(datetime.now(UTC))
            if not args.once:
                os.system("cls" if os.name == "nt" else "clear")
            print(screen, flush=True)
            if args.once:
                return 0
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        return 0
    finally:
        runner.close()


if __name__ == "__main__":
    raise SystemExit(main())
