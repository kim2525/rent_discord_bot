from __future__ import annotations

import re

from config import COMMUTE_MODES
from models import CommuteDurations

_HOURS_RE = re.compile(r"(\d+)\s*小時")
_MINUTES_RE = re.compile(r"(\d+)\s*分鐘")


def parse_commute_minutes(duration_text: str | None) -> int | None:
    """將「15 分鐘」「1 小時 5 分鐘」等中文時間字串解析為分鐘數。"""
    if not duration_text:
        return None
    hours = _HOURS_RE.search(duration_text)
    minutes = _MINUTES_RE.search(duration_text)
    if not hours and not minutes:
        return None
    total = (int(hours.group(1)) * 60 if hours else 0) + (int(minutes.group(1)) if minutes else 0)
    return total


def should_notify(
    durations: CommuteDurations | None, max_minutes: dict[str, int | None]
) -> bool:
    """OR 過濾：只有當『所有已設上限的模式都超時』時才回 False（不通知）。

    durations 為 None（通勤未啟用 / 全失敗）或無任何有效檢查 → 一律通知。
    """
    if durations is None:
        return True

    checks: list[tuple[int, int]] = []
    for mode in COMMUTE_MODES:
        limit = max_minutes.get(mode)
        if limit is None:
            continue
        minutes = parse_commute_minutes(getattr(durations, mode))
        if minutes is None:
            continue
        checks.append((minutes, limit))

    if checks and all(minutes > limit for minutes, limit in checks):
        return False
    return True
