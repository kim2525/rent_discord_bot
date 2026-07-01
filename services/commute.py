from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request

from config import COMMUTE_MODES
from models import CommuteDurations

logger = logging.getLogger(__name__)

_ENDPOINT = "https://maps.googleapis.com/maps/api/distancematrix/json"
_TIMEOUT_SECONDS = 15


def _fetch_one(origin: str, destination: str, mode: str, api_key: str) -> str | None:
    """同步呼叫 Google Distance Matrix，回該模式的時間字串或 None。"""
    params = urllib.parse.urlencode(
        {
            "origins": origin,
            "destinations": destination,
            "mode": mode,
            "language": "zh-TW",
            "key": api_key,
        }
    )
    url = f"{_ENDPOINT}?{params}"
    try:
        with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read())
    except (OSError, json.JSONDecodeError) as err:
        logger.warning("[Commute] %s 查詢失敗：%s", mode, err)
        return None

    try:
        element = data["rows"][0]["elements"][0]
    except (KeyError, IndexError):
        return None
    if element.get("status") != "OK" or "duration" not in element:
        return None
    return element["duration"]["text"]


async def get_commute_durations(
    origin: str, destination: str, api_key: str
) -> CommuteDurations:
    """並行查三種交通模式，回 CommuteDurations。"""
    results = await asyncio.gather(
        *(asyncio.to_thread(_fetch_one, origin, destination, mode, api_key) for mode in COMMUTE_MODES)
    )
    return CommuteDurations(**dict(zip(COMMUTE_MODES, results)))
