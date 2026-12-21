"""Plain-text screen for the hourly check. Describes the market only; never says buy or sell."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from axq.hourly_check.journal import TrackRecord
from axq.hourly_check.levels import ROUND_LABEL, Level
from axq.hourly_check.models import RangeForecast

MYT = ZoneInfo("Asia/Kuala_Lumpur")
MAX_ROUND_NUMBERS_PER_SIDE = 2
TRUSTED_HIT_RATE = 0.53
TRUSTED_SAMPLE = 500
FOOTER = "只读行情，不下单。每根 K 线开盘后自动更新，关掉窗口即停止。"


@dataclass(frozen=True)
class CheckView:
    now: datetime
    candle_open: datetime
    price: float
    size: RangeForecast | None
    prob_up: float
    bucket_hit: tuple[float, int] | None
    above: list[Level]
    below: list[Level]
    record: TrackRecord


def _clock(at: datetime) -> str:
    return at.astimezone(MYT).strftime("%H:%M")


def _price(value: float) -> str:
    return f"{value:.0f}" if value == round(value) else f"{value:.2f}"


def _size_line(size: RangeForecast | None) -> str:
    if size is None:
        return "预计波幅    未通过检验，暂不显示"
    if size.vs_typical >= 1.1:
        compare = f"比平时大，约平时的 {size.vs_typical:.1f} 倍"
    elif size.vs_typical <= 0.9:
        compare = f"比平时小，约平时的 {size.vs_typical:.1f} 倍"
    else:
        compare = "和平时差不多"
    return (
        f"预计波幅    高低差约 {size.expected:.1f} 美元"
        f"（80% 的情况在 {size.low80:.1f}–{size.high80:.1f} 之间），{compare}"
    )


def _direction_line(prob_up: float, bucket_hit: tuple[float, int] | None) -> str:
    up = round(prob_up * 100)
    line = f"方向        涨 {up}% / 跌 {100 - up}% —— "
    if bucket_hit is None or bucket_hit[1] == 0:
        return line + "接近抛硬币，还没有这种把握的检验记录"
    hit, n = bucket_hit
    if hit >= TRUSTED_HIT_RATE and n >= TRUSTED_SAMPLE:
        return line + f"历史上这种把握猜对 {hit:.0%}（{n} 次），优势很小"
    return line + f"接近抛硬币，历史上这种把握只猜对 {hit:.0%}（{n} 次）"


def format_levels(levels: list[Level]) -> str:
    """Nearest first. Every real high/low is kept; only round numbers are capped."""
    rounds = [lv for lv in levels if lv.label == ROUND_LABEL][:MAX_ROUND_NUMBERS_PER_SIDE]
    shown = [lv for lv in levels if lv.label != ROUND_LABEL or lv in rounds]
    return "  ".join(f"{_price(lv.price)}（{lv.label}）" for lv in shown) if shown else "附近没有"


def _record_lines(record: TrackRecord) -> list[str]:
    if record.hours == 0 or record.last is None:
        return ["往绩        还没有记录，开着窗口每小时会自动积累"]
    last = record.last
    band = "区间内" if last.in_band else "区间外"
    called = "猜涨" if last.called_up else "猜跌"
    went = "实际涨" if last.went_up else "实际跌"
    verdict = "对" if last.called_up == last.went_up else "错"
    return [
        f"往绩（最近 7 天，共 {record.hours} 小时）",
        f"  波幅落在 80% 区间内：{record.in_band:.0%}     方向猜对：{record.direction_hit:.0%}",
        f"  上一根（{_clock(last.candle_open)}）：预计 {last.expected:.1f}，"
        f"实际 {last.actual_range:.1f}（{band}）；{called}，{went}，{verdict}",
    ]


def render_check(view: CheckView) -> str:
    end = view.candle_open + timedelta(hours=1)
    lines = [
        f"黄金 XAUUSD · 下一小时体检        更新于 {_clock(view.now)}"
        f"（这一根：{_clock(view.candle_open)}–{_clock(end)}，马来西亚时间）",
        f"现价 {view.price:.2f}",
        "",
        _size_line(view.size),
        _direction_line(view.prob_up, view.bucket_hit),
        f"关键价位    上方 {format_levels(view.above)}",
        f"            下方 {format_levels(view.below)}",
        "",
        *_record_lines(view.record),
        "",
        FOOTER,
    ]
    return "\n".join(lines)


def render_status(message: str, now: datetime) -> str:
    return "\n".join(
        [
            f"黄金 XAUUSD · 下一小时体检        {_clock(now)}（马来西亚时间）",
            "",
            message,
            "",
            FOOTER,
        ]
    )


__all__ = ["CheckView", "format_levels", "render_check", "render_status"]
