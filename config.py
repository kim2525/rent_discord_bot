from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN: str | None = os.getenv("DISCORD_TOKEN")
GOOGLE_API_KEY: str | None = os.getenv("GOOGLE_API_KEY")

DEFAULT_INTERVAL_MINUTES = 30
COMMUTE_MODES: tuple[str, ...] = ("walking", "transit", "bicycling")
FAVORITE_CUSTOM_ID_PREFIX = "fav"
VISIT_CUSTOM_ID_PREFIX = "visit"
BOOK_CUSTOM_ID_PREFIX = "book"

# 已約看房選單範圍
VISIT_DATE_RANGE_DAYS = 14        # 日期下拉：今天起未來 14 天
VISIT_TIME_START_HOUR = 10        # 時間下拉起始整點
VISIT_TIME_END_HOUR = 22          # 時間下拉結束整點（含）

# LINE URL scheme bases（見規格 §2）
LINE_ADD_FRIEND_BASE = "https://line.me/R/ti/p/"   # 之後接 percent-encoded LINE ID
LINE_SHARE_BASE = "https://line.me/R/share"        # ?text=<percent-encoded 模板>

DATA_FILE = "data.json"


def require_token() -> str:
    if not DISCORD_TOKEN:
        raise RuntimeError("缺少 DISCORD_TOKEN，請設定 discord_bot/.env")
    return DISCORD_TOKEN
