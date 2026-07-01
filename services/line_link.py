from __future__ import annotations

from urllib.parse import quote

from config import LINE_ADD_FRIEND_BASE, LINE_SHARE_BASE

_TEMPLATE = (
    "你好，請問是房東先生/小姐嗎？我在網路上看到您刊登的租屋資訊：\n"
    "• 物件位置：{address}\n"
    "• 租金：{price}\n\n"
    "我對這個物件非常感興趣，本身有穩定的工作與收入，不菸不寵，生活習慣良好。\n"
    "想預約時間看房，我方便的時間為：【{visit_time}】。\n"
    "請問這幾天方便安排時間過去參觀嗎？再麻煩您回覆了，謝謝！"
)

_NOT_FOUND_MESSAGE = "此物件未提供 LINE，請改用電話或自行聯絡。"


def build_visit_template(address: str, price: str, visit_time: str) -> str:
    """以物件資訊填入看房模板。"""
    return _TEMPLATE.format(address=address, price=price, visit_time=visit_time)


def build_add_friend_url(line_id: str) -> str:
    """加房東 LINE 好友連結；@ 前綴（官方帳號）保留不編碼。"""
    return f"{LINE_ADD_FRIEND_BASE}{quote(line_id, safe='@')}"


def build_share_url(text: str) -> str:
    """帶入文字連結：開啟 LINE 並預填 text，由使用者選擇傳送對象。"""
    return f"{LINE_SHARE_BASE}?text={quote(text)}"


def build_visit_response(
    line_id: str | None, address: str, price: str, visit_time: str
) -> str:
    """組裝要回覆給使用者的訊息內容。無 LINE ID 時只回查無、不附連結。"""
    if not line_id:
        return _NOT_FOUND_MESSAGE
    template = build_visit_template(address, price, visit_time)
    add_url = build_add_friend_url(line_id)
    share_url = build_share_url(template)
    return (
        "📅 預約看房 LINE 連結\n"
        f"① 加房東好友：{add_url}\n"
        f"② 帶入文字（點開後選擇傳給房東）：{share_url}\n\n"
        "———\n以下為模板文字，可直接複製：\n"
        f"{template}"
    )
