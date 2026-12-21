"""Streamlit entrypoint; started by scripts/gold_workspace.py."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import streamlit as st

from axq.gold_workspace.page import render_page
from axq.gold_workspace.service import GoldWorkspace

RUNTIME_DIR = Path(__file__).resolve().parents[3] / "runtime" / "gold-workspace"


@st.cache_resource(show_spinner=False)
def _workspace() -> GoldWorkspace:
    import MetaTrader5 as mt5  # type: ignore[import-untyped]

    return GoldWorkspace(mt5, RUNTIME_DIR, terminal=os.environ.get("AXQ_MT5_TERMINAL"))


@st.fragment(run_every=30)
def _live() -> None:
    render_page(_workspace(), datetime.now(UTC))


st.set_page_config(page_title="黄金工作台", page_icon=":material/monitoring:")
_live()
