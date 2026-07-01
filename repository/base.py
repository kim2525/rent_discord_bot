from __future__ import annotations

from abc import ABC, abstractmethod

from models import BookedVisit, CommuteDurations, Settings


class BotRepository(ABC):
    """設定、已見 ID、通勤快取、收藏的持久化抽象介面。"""

    @abstractmethod
    def get_settings(self) -> Settings: ...

    @abstractmethod
    def update_settings(self, **fields) -> Settings: ...

    @abstractmethod
    def is_seen(self, listing_id: str) -> bool: ...

    @abstractmethod
    def add_seen(self, listing_id: str) -> None: ...

    @abstractmethod
    def get_commute(self, address: str) -> CommuteDurations | None: ...

    @abstractmethod
    def set_commute(self, address: str, durations: CommuteDurations) -> None: ...

    @abstractmethod
    def is_favorited(self, listing_id: str) -> bool: ...

    @abstractmethod
    def add_favorited(self, listing_id: str) -> None: ...

    @abstractmethod
    def is_booked(self, listing_id: str) -> bool: ...

    @abstractmethod
    def add_booked(self, visit: BookedVisit) -> None: ...

    @abstractmethod
    def get_booked(self) -> list[BookedVisit]: ...
