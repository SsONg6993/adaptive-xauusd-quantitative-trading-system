"""The workspace page. Describes how far price may travel; never says buy or sell."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from axq.gold_workspace.journal import WINDOW_DAYS, TrackRecord
from axq.gold_workspace.service import GoldWorkspace, Snapshot, probability_text
from axq.gold_workspace.validation import CalibrationRow
from axq.hourly_check.feed import MarketUnavailable

MYT = ZoneInfo("Asia/Kuala_Lumpur")


def render_page(workspace: GoldWorkspace, now: datetime) -> None:
    clock = now.astimezone(MYT).strftime("%H:%M:%S")
    st.title("黄金工作台")
    try:
        snapshot = workspace.snapshot(now)
    except MarketUnavailable as exc:
        st.info(str(exc))
        st.caption(f"{clock}（马来西亚时间）")
        return
    st.markdown(f"### XAUUSD {snapshot.price:.2f}")
    st.caption(f"更新于 {clock}（马来西亚时间），每 30 秒更新。只读行情，不下单。")
    for view in snapshot.horizons:
        if view.problem:
            st.caption(f"{view.label}：暂不显示，原因是{view.problem}。")
    _calculator(snapshot)
    _levels(snapshot)
    _widths(snapshot)
    st.caption(
        "方向没有可靠优势：4 小时、1 天、5 天的方向模型在检验中都没赢过“每次都猜涨”，"
        "所以这里不给涨跌信号。上面的概率只说会不会碰到，不说碰到之后往哪走。"
    )
    _track_record(snapshot.record)
    _history(snapshot)


def _calculator(snapshot: Snapshot) -> None:
    st.subheader("价位计算器")
    # The default is set once, so a refresh never overwrites the price being studied.
    st.session_state.setdefault("target", round(snapshot.price + 10, 2))
    target = float(st.number_input("输入一个价格", min_value=0.01, step=1.0, key="target"))
    distance = target - snapshot.price
    side = "上方" if distance >= 0 else "下方"
    st.caption(f"在现价{side} {abs(distance):.2f} 美元。碰到它的概率：")
    for column, view, chance in zip(
        st.columns(len(snapshot.horizons)), snapshot.horizons, snapshot.touch(target), strict=True
    ):
        column.metric(view.label, probability_text(chance))


def _levels(snapshot: Snapshot) -> None:
    st.subheader("关键价位")
    rows = []
    for level in snapshot.levels:
        row = {
            "价位": f"{level.price:.2f}",
            "说明": level.label,
            "距现价": f"{level.price - snapshot.price:+.2f}",
        }
        for view, chance in zip(snapshot.horizons, snapshot.touch(level.price), strict=True):
            row[view.label] = probability_text(chance)
        rows.append(row)
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("附近没有关键价位。")


def _widths(snapshot: Snapshot) -> None:
    st.subheader("预计波幅")
    st.caption("最高价和最低价之间的差，单位是美元。")
    for column, view in zip(st.columns(len(snapshot.horizons)), snapshot.horizons, strict=True):
        if view.width is None:
            column.metric(f"{view.label}波幅", "暂不显示")
            continue
        column.metric(f"{view.label}波幅", f"{view.width.expected:.1f}")
        column.caption(f"80% 的情况在 {view.width.low80:.1f}–{view.width.high80:.1f}")


def _calibration(rows: list[CalibrationRow]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "说的概率（平均）": [f"{r.said:.0%}" for r in rows],
            "实际碰到": [f"{r.happened:.0%}" for r in rows],
            "次数": [r.count for r in rows],
        }
    )


def _track_record(record: TrackRecord) -> None:
    st.subheader("真实成绩单")
    if not record.horizons:
        st.caption("还没有到期的预测。页面开着时，每小时自动记录一组，到期后自动打分。")
        return
    parts = [f"{r.horizon} 小时 {r.in_band:.0%}（{r.forecasts} 次）" for r in record.horizons]
    st.caption(f"最近 {WINDOW_DAYS} 天。波幅落在 80% 区间内：" + "，".join(parts))
    st.dataframe(_calibration(record.calibration), hide_index=True, width="stretch")
    st.caption("两列越接近越准。相邻几小时的预测互相重叠，次数少时参考价值不大。")


def _history(snapshot: Snapshot) -> None:
    with st.expander("历史检验：说多少，实际发生多少"):
        for view in snapshot.horizons:
            gain = 1 - view.report.brier / view.report.naive_brier
            st.caption(
                f"{view.label}：2021 年起每季度用之前的数据训练，截至 {view.report.through}。"
                f"误差比简单频率低 {gain:.1%}。"
            )
            st.dataframe(_calibration(view.report.calibration), hide_index=True, width="stretch")


__all__ = ["render_page"]
