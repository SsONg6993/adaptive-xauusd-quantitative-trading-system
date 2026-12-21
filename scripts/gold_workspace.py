"""Start the local gold workspace page and open it in the browser.

Read-only: market data only, no account access and no orders. Listens on 127.0.0.1 only.
Closing this window stops the page.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 8511
URL = f"http://127.0.0.1:{PORT}"
START_TIMEOUT_SECONDS = 60


def server_command() -> list[str]:
    app = ROOT / "src" / "axq" / "gold_workspace" / "app.py"
    options = {
        "--server.address": "127.0.0.1",
        "--server.port": str(PORT),
        "--server.headless": "true",
        "--server.fileWatcherType": "none",
        "--browser.gatherUsageStats": "false",
        "--client.toolbarMode": "minimal",
    }
    flat = [part for pair in options.items() for part in pair]
    return [sys.executable, "-m", "streamlit", "run", str(app), *flat]


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2) as response:
            return bool(response.status == 200)
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if is_healthy():
        print(f"黄金工作台已经在运行：{URL}")
        if not args.no_browser:
            webbrowser.open(URL)
        return 0
    env = os.environ | {"PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    server = subprocess.Popen(server_command(), cwd=ROOT, env=env)
    try:
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while not is_healthy():
            if server.poll() is not None or time.monotonic() > deadline:
                print("黄金工作台没有启动成功，请看上面的提示。")
                return 1
            time.sleep(0.5)
        print(f"黄金工作台已启动：{URL}\n请保持这个窗口打开，关掉它网页就停止更新。")
        if not args.no_browser:
            webbrowser.open(URL)
        return server.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if server.poll() is None:
            server.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
