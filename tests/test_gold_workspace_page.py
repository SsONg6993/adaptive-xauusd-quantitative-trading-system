from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parents[1]


def _open_page(tmp: str) -> None:
    from datetime import UTC, datetime, timedelta
    from pathlib import Path as P

    import streamlit as st

    from axq.gold_workspace import service as service_module
    from axq.gold_workspace.page import render_page
    from tests.hourly_check_support import LAST_OPEN, FakeMT5

    service_module.gate_problem = lambda report: "测试：不准" if report.horizon == 23 else None
    if "workspace" not in st.session_state:
        st.session_state.workspace = service_module.GoldWorkspace(
            FakeMT5(), P(tmp), history_start=datetime(2021, 10, 1, tzinfo=UTC),
            first_quarter="2022-01-01", sleep=lambda _s: None,
        )
    render_page(st.session_state.workspace, LAST_OPEN + timedelta(minutes=20))


def _closed_page(tmp: str) -> None:
    from datetime import timedelta
    from pathlib import Path as P

    from axq.gold_workspace.page import render_page
    from axq.gold_workspace.service import GoldWorkspace
    from tests.hourly_check_support import LAST_OPEN, FakeMT5

    render_page(GoldWorkspace(FakeMT5(), P(tmp)), LAST_OPEN + timedelta(hours=22.5))


def _text(app: AppTest) -> str:
    return "\n".join(
        str(e.value) for kind in ("title", "header", "subheader", "markdown", "caption", "info")
        for e in app.get(kind)
    )


def test_page_shows_every_section_without_trade_advice(tmp_path: Path) -> None:
    app = AppTest.from_function(_open_page, args=(str(tmp_path),), default_timeout=60).run()

    assert not app.exception
    text = _text(app)
    for part in ("价位计算器", "关键价位", "预计波幅", "真实成绩单", "方向没有可靠优势"):
        assert part in text
    assert "买入" not in text and "卖出" not in text
    assert "测试：不准" in text  # a hidden horizon says why
    assert "暂不显示" in {m.value for m in app.metric}


def test_calculator_answers_for_a_typed_price(tmp_path: Path) -> None:
    app = AppTest.from_function(_open_page, args=(str(tmp_path),), default_timeout=60).run()
    price = app.number_input[0].value
    app.number_input[0].set_value(price + 500).run()

    assert not app.exception
    assert [m.value for m in app.metric if m.label in ("1 小时内", "4 小时内")] == ["不到 1%"] * 2


def test_closed_market_page_has_a_reason_and_no_numbers(tmp_path: Path) -> None:
    app = AppTest.from_function(_closed_page, args=(str(tmp_path),), default_timeout=60).run()

    assert not app.exception
    assert "休市中" in _text(app)
    assert len(app.metric) == 0 and len(app.number_input) == 0


def _launcher() -> Any:
    spec = importlib.util.spec_from_file_location("gw", ROOT / "scripts/gold_workspace.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_launcher_is_local_only_and_reuses_a_running_page(monkeypatch: pytest.MonkeyPatch) -> None:
    launcher = _launcher()
    command = launcher.server_command()
    assert command[command.index("--server.address") + 1] == "127.0.0.1"

    opened: list[str] = []
    monkeypatch.setattr(launcher, "is_healthy", lambda: True)
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    monkeypatch.setattr(launcher.subprocess, "Popen", lambda *a, **k: pytest.fail("started twice"))

    assert launcher.main([]) == 0
    assert opened == [launcher.URL]
