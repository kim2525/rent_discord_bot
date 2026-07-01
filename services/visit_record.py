from __future__ import annotations

import datetime
import logging

import discord

from models import BookedVisit

logger = logging.getLogger(__name__)

_WEEKDAY_ZH = "一二三四五六日"   # date.weekday(): 0=週一 .. 6=週日
_BOOKED_EMBED_COLOR = 0x2ECC71  # 綠色：已約看房


def _weekday_zh(d: datetime.date) -> str:
    return _WEEKDAY_ZH[d.weekday()]


def build_date_options(today: datetime.date, days: int) -> list[tuple[str, str]]:
    """今天起 days 天的 (value=ISO 日期, label="M/D (星期)")。"""
    options: list[tuple[str, str]] = []
    for offset in range(days):
        d = today + datetime.timedelta(days=offset)
        options.append((d.isoformat(), f"{d.month}/{d.day} ({_weekday_zh(d)})"))
    return options


def build_time_options(start_hour: int, end_hour: int) -> list[tuple[str, str]]:
    """start_hour..end_hour（含）每整點的 (value, label)，皆為 "HH:00"。"""
    options: list[tuple[str, str]] = []
    for hour in range(start_hour, end_hour + 1):
        value = f"{hour:02d}:00"
        options.append((value, value))
    return options


def format_visit_time(date_str: str, time_str: str) -> str:
    """把 ISO 日期 + "HH:00" 正規化為 "YYYY-MM-DD (星期) HH:00"。"""
    d = datetime.date.fromisoformat(date_str)
    return f"{date_str} ({_weekday_zh(d)}) {time_str}"


def build_booked_embed(visit: BookedVisit) -> discord.Embed:
    """已約看房行程卡 embed（貼到預約頻道用）。"""
    embed = discord.Embed(title="✅ 已約看房", color=_BOOKED_EMBED_COLOR)
    embed.add_field(name="🕒 看房時間", value=visit.visit_time, inline=False)
    embed.add_field(name="💰 租金", value=visit.price, inline=True)
    embed.add_field(name="📍 地址", value=visit.address, inline=True)
    embed.add_field(name="🔗 連結", value=visit.url, inline=False)
    if visit.booked_by:
        embed.set_footer(text=f"記錄者：{visit.booked_by}")
    return embed
