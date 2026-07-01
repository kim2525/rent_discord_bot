import datetime

import discord

from models import BookedVisit
from services.visit_record import (
    build_booked_embed,
    build_date_options,
    build_time_options,
    format_visit_time,
)


def test_build_date_options_starts_today_with_weekday_label():
    today = datetime.date(2026, 6, 23)  # 週二
    options = build_date_options(today, 14)
    assert len(options) == 14
    assert options[0] == ("2026-06-23", "6/23 (二)")
    assert options[-1][0] == "2026-07-06"  # 23 + 13 天


def test_build_time_options_covers_every_hour_inclusive():
    options = build_time_options(10, 22)
    assert len(options) == 13
    assert options[0] == ("10:00", "10:00")
    assert options[-1] == ("22:00", "22:00")


def test_format_visit_time_appends_chinese_weekday():
    assert format_visit_time("2026-06-28", "15:00") == "2026-06-28 (日) 15:00"


def test_build_booked_embed_contains_time_address_price_url():
    visit = BookedVisit(
        listing_id="123",
        url="https://rent.591.com.tw/123",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time="2026-06-28 (日) 15:00",
        booked_by="@me",
    )
    embed = build_booked_embed(visit)
    assert isinstance(embed, discord.Embed)
    assert embed.title == "✅ 已約看房"
    field_values = [f.value for f in embed.fields]
    assert "2026-06-28 (日) 15:00" in field_values
    assert "中正區-忠孝東路" in field_values
    assert "1.2萬" in field_values
    assert "https://rent.591.com.tw/123" in field_values
    assert "@me" in (embed.footer.text or "")
