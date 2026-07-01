from __future__ import annotations

import json
import logging

from config import DEFAULT_INTERVAL_MINUTES
from models import BookedVisit, CommuteDurations, Settings
from repository.base import BotRepository

logger = logging.getLogger(__name__)


class JsonRepository(BotRepository):
    """以單一 JSON 檔持久化所有狀態。讀檔失敗/格式不符 → 退回空狀態。"""

    def __init__(self, path: str) -> None:
        self._path = path
        self._data = self._load()

    def _load(self) -> dict:
        try:
            with open(self._path, encoding="utf-8") as f:
                raw = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return self._empty()

        # 舊格式：純陣列 → 視為 seen ids
        if isinstance(raw, list):
            data = self._empty()
            data["seen_ids"] = list(raw)
            return data

        empty = self._empty()
        return {
            "settings": {**empty["settings"], **raw.get("settings", {})},
            "seen_ids": list(raw.get("seen_ids", [])),
            "commute_cache": dict(raw.get("commute_cache", {})),
            "favorited_ids": list(raw.get("favorited_ids", [])),
            "booked_visits": list(raw.get("booked_visits", [])),
        }

    @staticmethod
    def _empty() -> dict:
        return {
            "settings": {
                "search_urls": [],
                "work_address": None,
                "max_minutes": {"walking": None, "transit": None, "bicycling": None},
                "interval_minutes": DEFAULT_INTERVAL_MINUTES,
                "notify_channel_id": None,
                "favorite_channel_id": None,
                "visit_channel_id": None,
                "default_visit_time": None,
            },
            "seen_ids": [],
            "commute_cache": {},
            "favorited_ids": [],
            "booked_visits": [],
        }

    def _save(self) -> None:
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            logger.exception("儲存 data.json 失敗")

    # --- settings ---
    def get_settings(self) -> Settings:
        s = self._data["settings"]
        return Settings(
            search_urls=list(s["search_urls"]),
            work_address=s["work_address"],
            max_minutes=dict(s["max_minutes"]),
            interval_minutes=s["interval_minutes"],
            notify_channel_id=s["notify_channel_id"],
            favorite_channel_id=s["favorite_channel_id"],
            visit_channel_id=s.get("visit_channel_id"),
            default_visit_time=s.get("default_visit_time"),
        )

    def update_settings(self, **fields) -> Settings:
        unknown = set(fields) - set(self._data["settings"])
        if unknown:
            raise KeyError(f"未知的設定欄位：{sorted(unknown)}")
        self._data["settings"].update(fields)
        self._save()
        return self.get_settings()

    # --- seen ids ---
    def is_seen(self, listing_id: str) -> bool:
        return listing_id in self._data["seen_ids"]

    def add_seen(self, listing_id: str) -> None:
        if listing_id not in self._data["seen_ids"]:
            self._data["seen_ids"].append(listing_id)
            self._save()

    # --- commute cache ---
    def get_commute(self, address: str) -> CommuteDurations | None:
        raw = self._data["commute_cache"].get(address)
        return CommuteDurations.from_dict(raw) if isinstance(raw, dict) else None

    def set_commute(self, address: str, durations: CommuteDurations) -> None:
        self._data["commute_cache"][address] = durations.to_dict()
        self._save()

    # --- favorites ---
    def is_favorited(self, listing_id: str) -> bool:
        return listing_id in self._data["favorited_ids"]

    def add_favorited(self, listing_id: str) -> None:
        if listing_id not in self._data["favorited_ids"]:
            self._data["favorited_ids"].append(listing_id)
            self._save()

    # --- booked visits ---
    def is_booked(self, listing_id: str) -> bool:
        return any(v["listing_id"] == listing_id for v in self._data["booked_visits"])

    def add_booked(self, visit: BookedVisit) -> None:
        record = visit.to_dict()
        visits = self._data["booked_visits"]
        for i, existing in enumerate(visits):
            if existing["listing_id"] == visit.listing_id:
                visits[i] = record       # upsert：改期覆寫
                break
        else:
            visits.append(record)
        self._save()

    def get_booked(self) -> list[BookedVisit]:
        return [BookedVisit.from_dict(v) for v in self._data["booked_visits"]]
