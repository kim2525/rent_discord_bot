from __future__ import annotations

from dataclasses import dataclass, field

from config import DEFAULT_INTERVAL_MINUTES


@dataclass
class Listing:
    id: str
    url: str
    title: str = "(無標題)"
    price: str = "(無租金)"
    address: str = "(無地址)"
    size: str = "(未標示)"
    image: str | None = None  # 物件縮圖網址；無圖時為 None

    @classmethod
    def from_dict(cls, raw: dict) -> "Listing":
        return cls(
            id=raw["id"],
            url=raw["url"],
            title=raw.get("title") or "(無標題)",
            price=raw.get("price") or "(無租金)",
            address=raw.get("address") or "(無地址)",
            size=raw.get("size") or "(未標示)",
            image=raw.get("image") or None,
        )


@dataclass
class CommuteDurations:
    walking: str | None = None
    transit: str | None = None
    bicycling: str | None = None

    def to_dict(self) -> dict:
        return {"walking": self.walking, "transit": self.transit, "bicycling": self.bicycling}

    @classmethod
    def from_dict(cls, raw: dict) -> "CommuteDurations":
        return cls(
            walking=raw.get("walking"),
            transit=raw.get("transit"),
            bicycling=raw.get("bicycling"),
        )


@dataclass
class BookedVisit:
    listing_id: str
    url: str
    address: str
    price: str
    visit_time: str               # 正規化字串，例 "2026-06-28 (日) 15:00"
    booked_by: str | None = None  # 記錄者顯示名稱 / mention
    created_at: str | None = None # ISO 時戳（記錄/更新當下）

    def to_dict(self) -> dict:
        return {
            "listing_id": self.listing_id,
            "url": self.url,
            "address": self.address,
            "price": self.price,
            "visit_time": self.visit_time,
            "booked_by": self.booked_by,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "BookedVisit":
        return cls(
            listing_id=raw["listing_id"],
            url=raw["url"],
            address=raw["address"],
            price=raw["price"],
            visit_time=raw["visit_time"],
            booked_by=raw.get("booked_by"),
            created_at=raw.get("created_at"),
        )


@dataclass
class Settings:
    search_urls: list[str] = field(default_factory=list)
    work_address: str | None = None
    max_minutes: dict[str, int | None] = field(
        default_factory=lambda: {"walking": None, "transit": None, "bicycling": None}
    )
    interval_minutes: int = DEFAULT_INTERVAL_MINUTES
    notify_channel_id: int | None = None
    favorite_channel_id: int | None = None
    visit_channel_id: int | None = None
    default_visit_time: str | None = None

    @classmethod
    def default(cls) -> "Settings":
        return cls()
