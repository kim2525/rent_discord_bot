import re

import discord

from views.listing_view import FavoriteButton, VisitButton, _extract_listing_fields, build_listing_view


def test_custom_id_encodes_listing_id():
    button = FavoriteButton("12345")
    assert button.custom_id == "fav:12345"


def test_template_regex_extracts_listing_id():
    match = FavoriteButton.__discord_ui_compiled_template__.match("fav:98765")
    assert match is not None
    assert match["id"] == "98765"


def test_build_listing_view_contains_one_favorite_button():
    view = build_listing_view("555")
    buttons = [c for c in view.children if isinstance(c, FavoriteButton)]
    assert len(buttons) == 1
    assert buttons[0].listing_id == "555"


def test_visit_button_custom_id_encodes_listing_id():
    assert VisitButton("12345").custom_id == "visit:12345"


def test_visit_button_template_regex_extracts_listing_id():
    match = VisitButton.__discord_ui_compiled_template__.match("visit:98765")
    assert match is not None
    assert match["id"] == "98765"


def test_build_listing_view_contains_favorite_and_visit_buttons():
    view = build_listing_view("555")
    assert sum(isinstance(c, FavoriteButton) for c in view.children) == 1
    assert sum(isinstance(c, VisitButton) for c in view.children) == 1


def test_extract_listing_fields_reads_url_price_address():
    embed = discord.Embed(title="🏠 591 新物件：套房", description="🔗 https://rent.591.com.tw/123")
    embed.add_field(name="💰 租金", value="1.2萬", inline=True)
    embed.add_field(name="📐 坪數", value="8 坪", inline=True)
    embed.add_field(name="📍 地址", value="中正區-忠孝東路", inline=False)
    url, price, address = _extract_listing_fields(embed)
    assert url == "https://rent.591.com.tw/123"
    assert price == "1.2萬"
    assert address == "中正區-忠孝東路"


def test_extract_listing_fields_returns_none_url_when_no_description():
    embed = discord.Embed(title="無描述")
    url, price, address = _extract_listing_fields(embed)
    assert url is None


def test_book_button_custom_id_encodes_listing_id():
    from views.listing_view import BookButton
    assert BookButton("12345").custom_id == "book:12345"


def test_book_button_template_regex_extracts_listing_id():
    from views.listing_view import BookButton
    match = BookButton.__discord_ui_compiled_template__.match("book:98765")
    assert match is not None
    assert match["id"] == "98765"


def test_build_listing_view_contains_favorite_visit_and_book_buttons():
    from views.listing_view import BookButton, FavoriteButton, VisitButton, build_listing_view
    view = build_listing_view("555")
    assert sum(isinstance(c, FavoriteButton) for c in view.children) == 1
    assert sum(isinstance(c, VisitButton) for c in view.children) == 1
    assert sum(isinstance(c, BookButton) for c in view.children) == 1
