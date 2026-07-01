from urllib.parse import quote

from services.line_link import (
    build_add_friend_url,
    build_share_url,
    build_visit_response,
    build_visit_template,
)


def test_template_fills_address_price_time():
    text = build_visit_template("中正區-忠孝東路", "1.2萬", "本週六下午")
    assert "• 物件位置：中正區-忠孝東路" in text
    assert "• 租金：1.2萬" in text
    assert "【本週六下午】" in text
    assert text.startswith("你好，請問是房東先生/小姐嗎？")


def test_template_allows_empty_visit_time():
    text = build_visit_template("A路", "1萬", "")
    assert "【】" in text


def test_add_friend_url_percent_encodes_id():
    assert build_add_friend_url("abc123") == "https://line.me/R/ti/p/abc123"
    # @ 前綴（官方帳號）保留
    assert build_add_friend_url("@shop").endswith("/@shop")


def test_share_url_percent_encodes_text_including_chinese():
    url = build_share_url("你好 hi")
    assert url.startswith("https://line.me/R/share?text=")
    assert quote("你好 hi") in url


def test_visit_response_with_line_contains_both_links_and_template():
    resp = build_visit_response("abc123", "中正區-忠孝東路", "1.2萬", "本週六下午")
    assert "https://line.me/R/ti/p/abc123" in resp          # 加好友連結
    assert "https://line.me/R/share?text=" in resp          # 帶入文字連結
    assert "中正區-忠孝東路" in resp and "本週六下午" in resp  # 模板已填入


def test_visit_response_without_line_is_not_found_message_and_no_links():
    resp = build_visit_response(None, "中正區-忠孝東路", "1.2萬", "本週六下午")
    assert "未提供 LINE" in resp
    assert "line.me" not in resp
