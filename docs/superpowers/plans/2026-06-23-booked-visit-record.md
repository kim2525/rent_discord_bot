# 已約看房記錄功能 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在每筆物件訊息新增「✅ 已約看房」按鈕，讓使用者用下拉選單選定看房日期/時間，持久化到 `data.json` 並把行程卡貼到預約頻道。

**Architecture:** 沿用既有分層 Clean Architecture 與 DynamicItem 按鈕模式。新增純函式 `services/visit_record.py`（日期/時間選項、時間格式化、行程卡 embed），`BookedVisit` model 與 repository `booked_visits` 持久化（依 `listing_id` upsert＝改期），以及 `views/listing_view.py` 的 `BookButton`（持久化按鈕）+ `BookVisitView`（ephemeral 暫時 View，兩個 Select + 確認鈕）。

**Tech Stack:** Python 3、discord.py（`app_commands`、`ui.DynamicItem`、`ui.View`、`ui.Select`）、dataclass、JSON 持久化、pytest + pytest-asyncio。

## Global Constraints

- **執行器一律 `py`，非 `python`**（Windows + PowerShell）。所有指令在 `discord_bot/` 目錄下執行。
- 日常測試指令：`py -m pytest tests/unit tests/system -v`（不需網路）。
- 每個檔案頂部 `from __future__ import annotations`；模組層 `logger = logging.getLogger(__name__)`；私有 helper 以 `_` 前綴。
- 例外用具體型別（`discord.DiscordException`、`discord.NotFound`、`ValueError`）；寬泛 `except Exception` 必搭 `logger.exception()`。
- Commit 用 Conventional Commits；一個 task 一次 commit。
- 常數值（verbatim）：`BOOK_CUSTOM_ID_PREFIX = "book"`、`VISIT_DATE_RANGE_DAYS = 14`、`VISIT_TIME_START_HOUR = 10`、`VISIT_TIME_END_HOUR = 22`。
- 看房時間顯示格式：`YYYY-MM-DD (中文星期) HH:00`，例 `2026-06-28 (日) 15:00`。中文星期序：`一二三四五六日`（`date.weekday()` 0=一）。

---

## File Structure

| 檔案 | 職責 | 變更 |
|------|------|------|
| `config.py` | 全域常數 | Modify：加 4 個常數 |
| `models.py` | 資料模型 | Modify：加 `BookedVisit` dataclass |
| `repository/base.py` | 持久化抽象介面 | Modify：加 3 個抽象方法 |
| `repository/json_repo.py` | JSON 持久化實作 | Modify：`booked_visits` 清單 + 實作 |
| `services/visit_record.py` | 純函式：選項/格式/embed | **Create** |
| `views/listing_view.py` | Discord UI 元件 | Modify：`_resolve_visit_channel` 抽模組層、`BookButton`、`BookVisitView`、`build_listing_view` |
| `main.py` | 組裝層 | Modify：註冊 `BookButton` DynamicItem |

---

## Task 1: Config 常數 + `BookedVisit` model

**Files:**
- Modify: `config.py`
- Modify: `models.py`
- Test: `tests/unit/test_config.py`, `tests/unit/test_models.py`

**Interfaces:**
- Produces: `config.BOOK_CUSTOM_ID_PREFIX: str`、`config.VISIT_DATE_RANGE_DAYS: int`、`config.VISIT_TIME_START_HOUR: int`、`config.VISIT_TIME_END_HOUR: int`
- Produces: `models.BookedVisit(listing_id: str, url: str, address: str, price: str, visit_time: str, booked_by: str | None = None, created_at: str | None = None)`，含 `to_dict() -> dict` 與 `from_dict(raw: dict) -> BookedVisit`

- [ ] **Step 1: 寫失敗測試（model round-trip）**

在 `tests/unit/test_models.py` 末尾加入：

```python
def test_booked_visit_round_trips_through_dict():
    from models import BookedVisit
    v = BookedVisit(
        listing_id="123",
        url="https://rent.591.com.tw/123",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time="2026-06-28 (日) 15:00",
        booked_by="@me",
        created_at="2026-06-23T10:00:00",
    )
    assert BookedVisit.from_dict(v.to_dict()) == v


def test_booked_visit_optional_fields_default_to_none():
    from models import BookedVisit
    v = BookedVisit.from_dict({
        "listing_id": "9",
        "url": "https://rent.591.com.tw/9",
        "address": "(無地址)",
        "price": "(無租金)",
        "visit_time": "2026-06-28 (日) 15:00",
    })
    assert v.booked_by is None
    assert v.created_at is None
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `py -m pytest tests/unit/test_models.py -v`
Expected: FAIL（`ImportError: cannot import name 'BookedVisit'`）

- [ ] **Step 3: 實作 `BookedVisit`**

在 `models.py` 的 `CommuteDurations` 之後（`Settings` 之前）加入：

```python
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
```

- [ ] **Step 4: 加 config 常數測試**

在 `tests/unit/test_config.py` 末尾加入：

```python
def test_book_visit_constants_present():
    import config
    assert config.BOOK_CUSTOM_ID_PREFIX == "book"
    assert config.VISIT_DATE_RANGE_DAYS == 14
    assert config.VISIT_TIME_START_HOUR == 10
    assert config.VISIT_TIME_END_HOUR == 22
```

- [ ] **Step 5: 跑測試確認失敗**

Run: `py -m pytest tests/unit/test_config.py -v`
Expected: FAIL（`AttributeError: module 'config' has no attribute 'BOOK_CUSTOM_ID_PREFIX'`）

- [ ] **Step 6: 實作 config 常數**

在 `config.py` 的 `VISIT_CUSTOM_ID_PREFIX = "visit"` 之後加入：

```python
BOOK_CUSTOM_ID_PREFIX = "book"

# 已約看房選單範圍
VISIT_DATE_RANGE_DAYS = 14        # 日期下拉：今天起未來 14 天
VISIT_TIME_START_HOUR = 10        # 時間下拉起始整點
VISIT_TIME_END_HOUR = 22          # 時間下拉結束整點（含）
```

- [ ] **Step 7: 跑測試確認通過**

Run: `py -m pytest tests/unit/test_models.py tests/unit/test_config.py -v`
Expected: PASS（全綠）

- [ ] **Step 8: Commit**

```bash
git add config.py models.py tests/unit/test_models.py tests/unit/test_config.py
git commit -m "feat: add BookedVisit model and booked-visit config constants"
```

---

## Task 2: Repository — `booked_visits` 持久化（含 upsert 改期）

**Files:**
- Modify: `repository/base.py`
- Modify: `repository/json_repo.py`
- Test: `tests/unit/test_repository_base.py`, `tests/unit/test_json_repo.py`

**Interfaces:**
- Consumes: `models.BookedVisit`（Task 1）
- Produces（`BotRepository` 抽象 + `JsonRepository` 實作）：
  - `is_booked(listing_id: str) -> bool`
  - `add_booked(visit: BookedVisit) -> None`（依 `listing_id` upsert：存在則覆寫、不存在則新增，並寫檔）
  - `get_booked() -> list[BookedVisit]`

- [ ] **Step 1: 寫失敗測試（抽象介面宣告）**

把 `tests/unit/test_repository_base.py` 的 `expected` 集合改為包含新方法：

```python
def test_declares_required_abstract_methods():
    expected = {
        "get_settings", "update_settings",
        "is_seen", "add_seen",
        "get_commute", "set_commute",
        "is_favorited", "add_favorited",
        "is_booked", "add_booked", "get_booked",
    }
    assert expected <= set(BotRepository.__abstractmethods__)
```

- [ ] **Step 2: 寫失敗測試（json 實作行為）**

在 `tests/unit/test_json_repo.py` 末尾加入：

```python
def _booked(listing_id="123", visit_time="2026-06-28 (日) 15:00"):
    from models import BookedVisit
    return BookedVisit(
        listing_id=listing_id,
        url=f"https://rent.591.com.tw/{listing_id}",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time=visit_time,
    )


def test_add_booked_and_is_booked(tmp_path):
    repo = _repo(tmp_path)
    assert repo.is_booked("123") is False
    repo.add_booked(_booked())
    assert repo.is_booked("123") is True


def test_get_booked_round_trips_across_reload(tmp_path):
    path = str(tmp_path / "data.json")
    JsonRepository(path).add_booked(_booked())
    booked = JsonRepository(path).get_booked()
    assert len(booked) == 1
    assert booked[0].listing_id == "123"
    assert booked[0].visit_time == "2026-06-28 (日) 15:00"


def test_add_booked_upserts_same_listing_as_reschedule(tmp_path):
    repo = _repo(tmp_path)
    repo.add_booked(_booked(visit_time="2026-06-25 (四) 10:00"))
    repo.add_booked(_booked(visit_time="2026-06-28 (日) 15:00"))
    booked = repo.get_booked()
    assert len(booked) == 1               # 仍只有一筆（改期、非新增）
    assert booked[0].visit_time == "2026-06-28 (日) 15:00"


def test_missing_booked_visits_field_is_tolerated(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"seen_ids": ["1"]}), encoding="utf-8")
    repo = JsonRepository(str(path))
    assert repo.get_booked() == []
    assert repo.is_booked("1") is False
```

- [ ] **Step 3: 跑測試確認失敗**

Run: `py -m pytest tests/unit/test_repository_base.py tests/unit/test_json_repo.py -v`
Expected: FAIL（`is_booked`/`add_booked`/`get_booked` 尚未定義；抽象集合不符）

- [ ] **Step 4: 實作抽象介面**

在 `repository/base.py`：頂部 import 改為 `from models import BookedVisit, CommuteDurations, Settings`；在 `add_favorited` 之後加入：

```python
    @abstractmethod
    def is_booked(self, listing_id: str) -> bool: ...

    @abstractmethod
    def add_booked(self, visit: BookedVisit) -> None: ...

    @abstractmethod
    def get_booked(self) -> list[BookedVisit]: ...
```

- [ ] **Step 5: 實作 JSON 持久化**

在 `repository/json_repo.py`：

1. 頂部 import 改為 `from models import BookedVisit, CommuteDurations, Settings`。
2. `_load()` 的回傳 dict 加一行 `booked_visits`：

```python
        return {
            "settings": {**empty["settings"], **raw.get("settings", {})},
            "seen_ids": list(raw.get("seen_ids", [])),
            "commute_cache": dict(raw.get("commute_cache", {})),
            "favorited_ids": list(raw.get("favorited_ids", [])),
            "booked_visits": list(raw.get("booked_visits", [])),
        }
```

3. `_empty()` 的回傳 dict 加 `"booked_visits": []`：

```python
            "seen_ids": [],
            "commute_cache": {},
            "favorited_ids": [],
            "booked_visits": [],
        }
```

4. 在 `add_favorited` 之後加入區塊：

```python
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
```

- [ ] **Step 6: 跑測試確認通過**

Run: `py -m pytest tests/unit/test_repository_base.py tests/unit/test_json_repo.py -v`
Expected: PASS（含向後相容、upsert 改期）

- [ ] **Step 7: Commit**

```bash
git add repository/base.py repository/json_repo.py tests/unit/test_repository_base.py tests/unit/test_json_repo.py
git commit -m "feat: persist booked_visits with listing-id upsert in repository"
```

---

## Task 3: `services/visit_record.py` 純函式

**Files:**
- Create: `services/visit_record.py`
- Test: `tests/unit/test_visit_record.py`

**Interfaces:**
- Consumes: `models.BookedVisit`（Task 1）
- Produces:
  - `build_date_options(today: datetime.date, days: int) -> list[tuple[str, str]]`，每項 `(value="YYYY-MM-DD", label="M/D (星期)")`
  - `build_time_options(start_hour: int, end_hour: int) -> list[tuple[str, str]]`，每項 `(value="HH:00", label="HH:00")`，含 `end_hour`
  - `format_visit_time(date_str: str, time_str: str) -> str` → `"YYYY-MM-DD (星期) HH:00"`
  - `build_booked_embed(visit: BookedVisit) -> discord.Embed`

- [ ] **Step 1: 寫失敗測試**

建立 `tests/unit/test_visit_record.py`：

```python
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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `py -m pytest tests/unit/test_visit_record.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'services.visit_record'`）

- [ ] **Step 3: 實作純函式模組**

建立 `services/visit_record.py`：

```python
from __future__ import annotations

import datetime
import logging

import discord

from models import BookedVisit

logger = logging.getLogger(__name__)

_WEEKDAY_ZH = "一二三四五六日"   # date.weekday(): 0=週一 .. 6=週日
_BOOKED_EMBED_COLOR = 0x2ECC71  # 綠色：已約看房


def _weekday_zh(d: datetime.date) -> str:
    return _WEEKDAY_ZH[d.weekday()]


def build_date_options(today: datetime.date, days: int) -> list[tuple[str, str]]:
    """今天起 days 天的 (value=ISO 日期, label="M/D (星期)")。"""
    options: list[tuple[str, str]] = []
    for offset in range(days):
        d = today + datetime.timedelta(days=offset)
        options.append((d.isoformat(), f"{d.month}/{d.day} ({_weekday_zh(d)})"))
    return options


def build_time_options(start_hour: int, end_hour: int) -> list[tuple[str, str]]:
    """start_hour..end_hour（含）每整點的 (value, label)，皆為 "HH:00"。"""
    options: list[tuple[str, str]] = []
    for hour in range(start_hour, end_hour + 1):
        value = f"{hour:02d}:00"
        options.append((value, value))
    return options


def format_visit_time(date_str: str, time_str: str) -> str:
    """把 ISO 日期 + "HH:00" 正規化為 "YYYY-MM-DD (星期) HH:00"。"""
    d = datetime.date.fromisoformat(date_str)
    return f"{date_str} ({_weekday_zh(d)}) {time_str}"


def build_booked_embed(visit: BookedVisit) -> discord.Embed:
    """已約看房行程卡 embed（貼到預約頻道用）。"""
    embed = discord.Embed(title="✅ 已約看房", color=_BOOKED_EMBED_COLOR)
    embed.add_field(name="🕒 看房時間", value=visit.visit_time, inline=False)
    embed.add_field(name="💰 租金", value=visit.price, inline=True)
    embed.add_field(name="📍 地址", value=visit.address, inline=True)
    embed.add_field(name="🔗 連結", value=visit.url, inline=False)
    if visit.booked_by:
        embed.set_footer(text=f"記錄者：{visit.booked_by}")
    return embed
```

- [ ] **Step 4: 跑測試確認通過**

Run: `py -m pytest tests/unit/test_visit_record.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add services/visit_record.py tests/unit/test_visit_record.py
git commit -m "feat: add visit_record helpers for date/time options and booked embed"
```

---

## Task 4: Views — `BookButton` + `BookVisitView` + 共用頻道解析

**Files:**
- Modify: `views/listing_view.py`
- Test: `tests/unit/test_listing_view.py`, `tests/system/test_book_visit_flow.py` (Create)

**Interfaces:**
- Consumes: `config.BOOK_CUSTOM_ID_PREFIX`、`config.VISIT_DATE_RANGE_DAYS`、`config.VISIT_TIME_START_HOUR`、`config.VISIT_TIME_END_HOUR`（Task 1）；`models.BookedVisit`（Task 1）；`repo.is_booked/add_booked/get_booked`（Task 2）；`services.visit_record.{build_date_options,build_time_options,format_visit_time,build_booked_embed}`（Task 3）；既有 `_extract_listing_fields`
- Produces:
  - 模組層 `_resolve_visit_channel(client) -> channel | None`
  - `BookButton(listing_id: str)`（DynamicItem，`custom_id == f"book:{id}"`）
  - `BookVisitView(listing_id, url, price, address, *, today=None)`，屬性 `selected_date`/`selected_time`（預設 `None`），方法 `async confirm(interaction) -> None`
  - `build_listing_view(listing_id)` 額外含 `BookButton`

- [ ] **Step 1: 寫失敗單元測試（按鈕 id / 模板 / view 組裝 / 頻道解析）**

在 `tests/unit/test_listing_view.py`：頂部 import 增加 `BookButton`、`build_listing_view` 已 import；末尾加入：

```python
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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `py -m pytest tests/unit/test_listing_view.py -v`
Expected: FAIL（`ImportError: cannot import name 'BookButton'`）

- [ ] **Step 3: 重構 `_resolve_visit_channel` 為模組層 + 改 `VisitModal` 使用**

在 `views/listing_view.py`：

1. import 區加入：

```python
import datetime

import config
from config import BOOK_CUSTOM_ID_PREFIX, FAVORITE_CUSTOM_ID_PREFIX, VISIT_CUSTOM_ID_PREFIX
from models import BookedVisit
from services.visit_record import (
    build_booked_embed,
    build_date_options,
    build_time_options,
    format_visit_time,
)
```
（保留既有 `from services.line_link import build_visit_response`、`from services.scraper import scrape_listing_line`；移除原本單獨的 `from config import FAVORITE_CUSTOM_ID_PREFIX, VISIT_CUSTOM_ID_PREFIX` 改為上面合併版。）

2. 在 `_extract_listing_fields` 之後加入模組層函式：

```python
def _resolve_visit_channel(client):
    """取得已設定且可用的預約看房頻道；未設定或找不到時回 None。"""
    channel_id = client.repo.get_settings().visit_channel_id
    if channel_id is None:
        return None
    return client.get_channel(channel_id)
```

3. 刪除 `VisitModal` 內的 `@staticmethod def _resolve_visit_channel(interaction)`，並把 `on_submit` 內的呼叫由
`channel = self._resolve_visit_channel(interaction) if line_id else None`
改為
`channel = _resolve_visit_channel(interaction.client) if line_id else None`。

- [ ] **Step 4: 實作 `BookButton` 與 `BookVisitView`**

在 `views/listing_view.py` 的 `VisitButton` 類別之後、`build_listing_view` 之前加入：

```python
class _DateSelect(discord.ui.Select):
    def __init__(self, options: list[tuple[str, str]]) -> None:
        super().__init__(
            placeholder="選擇看房日期",
            min_values=1,
            max_values=1,
            options=[discord.SelectOption(label=label, value=value) for value, label in options],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        self.view.selected_date = self.values[0]
        await interaction.response.defer()


class _TimeSelect(discord.ui.Select):
    def __init__(self, options: list[tuple[str, str]]) -> None:
        super().__init__(
            placeholder="選擇看房時間",
            min_values=1,
            max_values=1,
            options=[discord.SelectOption(label=label, value=value) for value, label in options],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        self.view.selected_time = self.values[0]
        await interaction.response.defer()


class _ConfirmBookButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(label="✅ 確認記錄", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.confirm(interaction)


class BookVisitView(discord.ui.View):
    """ephemeral 暫時 View：日期下拉 + 時間下拉 + 確認鈕；確認後持久化並貼預約頻道。"""

    def __init__(self, listing_id: str, url: str, price: str, address: str,
                 *, today: datetime.date | None = None) -> None:
        super().__init__(timeout=300)
        self.listing_id = listing_id
        self.url = url
        self.price = price
        self.address = address
        self.selected_date: str | None = None
        self.selected_time: str | None = None
        today = today or datetime.date.today()
        self.add_item(_DateSelect(build_date_options(today, config.VISIT_DATE_RANGE_DAYS)))
        self.add_item(_TimeSelect(build_time_options(config.VISIT_TIME_START_HOUR, config.VISIT_TIME_END_HOUR)))
        self.add_item(_ConfirmBookButton())

    async def confirm(self, interaction: discord.Interaction) -> None:
        if not (self.selected_date and self.selected_time):
            await interaction.response.send_message("請先選好日期與時間。", ephemeral=True)
            return

        repo = interaction.client.repo
        visit_time = format_visit_time(self.selected_date, self.selected_time)
        old_time = self._existing_visit_time(repo)
        booked_by = getattr(interaction.user, "mention", None) or getattr(
            interaction.user, "display_name", None
        )
        visit = BookedVisit(
            listing_id=self.listing_id,
            url=self.url,
            address=self.address,
            price=self.price,
            visit_time=visit_time,
            booked_by=booked_by,
            created_at=datetime.datetime.now().isoformat(timespec="seconds"),
        )
        repo.add_booked(visit)

        embed = build_booked_embed(visit)
        note = f"（已更新：原 {old_time} → 新 {visit_time}）" if old_time else None
        channel = _resolve_visit_channel(interaction.client)
        if channel is not None and await self._post_to_channel(channel, embed, note, interaction):
            return
        await self._reply_ephemeral(interaction, embed, note)

    def _existing_visit_time(self, repo) -> str | None:
        for v in repo.get_booked():
            if v.listing_id == self.listing_id:
                return v.visit_time
        return None

    @staticmethod
    async def _post_to_channel(channel, embed, note, interaction: discord.Interaction) -> bool:
        """貼行程卡到預約頻道；成功回 True 並把暫存 ephemeral 改為確認字樣。失敗回 False 以便退回臨時訊息。"""
        try:
            await channel.send(content=note, embed=embed)
        except discord.DiscordException:
            logger.exception("[Book] 發送預約看房頻道失敗，改以臨時訊息回覆")
            return False
        summary = "已更新看房時間。" if note else "已記錄看房時間。"
        try:
            await interaction.response.edit_message(content=summary, view=None)
        except discord.DiscordException:
            logger.debug("[Book] 更新暫存回應失敗（可忽略）")
        return True

    @staticmethod
    async def _reply_ephemeral(interaction: discord.Interaction, embed, note) -> None:
        content = note or "已記錄看房時間（尚未設定預約頻道，僅你看得到）。"
        await interaction.response.send_message(content=content, embed=embed, ephemeral=True)


class BookButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{BOOK_CUSTOM_ID_PREFIX}:(?P<id>\d+)",
):
    """「✅ 已約看房」按鈕：彈出日期/時間選單。custom_id 內含 listing id。"""

    def __init__(self, listing_id: str) -> None:
        self.listing_id = listing_id
        super().__init__(
            discord.ui.Button(
                label="✅ 已約看房",
                style=discord.ButtonStyle.success,
                custom_id=f"{BOOK_CUSTOM_ID_PREFIX}:{listing_id}",
            )
        )

    @property
    def custom_id(self) -> str:
        return self.item.custom_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["id"])

    async def callback(self, interaction: discord.Interaction) -> None:
        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        url, price, address = _extract_listing_fields(embed) if embed else (None, None, None)
        if url is None:
            await interaction.response.send_message(
                "無法讀取物件資訊，請重試。", ephemeral=True
            )
            return
        view = BookVisitView(self.listing_id, url, price or "(無租金)", address or "(無地址)")
        await interaction.response.send_message(
            "請選擇看房日期與時間：", view=view, ephemeral=True
        )
```

- [ ] **Step 5: `build_listing_view` 加入 `BookButton`**

把 `build_listing_view` 改為：

```python
def build_listing_view(listing_id: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(FavoriteButton(listing_id))
    view.add_item(VisitButton(listing_id))
    view.add_item(BookButton(listing_id))
    return view
```

- [ ] **Step 6: 跑單元測試確認通過 + 既有不破**

Run: `py -m pytest tests/unit/test_listing_view.py tests/system/test_visit_flow.py -v`
Expected: PASS（含既有 VisitModal 流程，因 `_resolve_visit_channel` 重構後行為不變）

- [ ] **Step 7: 寫系統測試（確認流程）**

建立 `tests/system/test_book_visit_flow.py`：

```python
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from models import BookedVisit
from views.listing_view import BookButton, BookVisitView


def _make_listing_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🏠 591 新物件：套房",
        description="🔗 https://rent.591.com.tw/123",
    )
    embed.add_field(name="💰 租金", value="1.2萬", inline=True)
    embed.add_field(name="📍 地址", value="中正區-忠孝東路", inline=False)
    return embed


@pytest.mark.asyncio
async def test_book_button_opens_view_with_selects():
    button = BookButton("123")
    interaction = MagicMock()
    interaction.message.embeds = [_make_listing_embed()]
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    view = interaction.response.send_message.call_args.kwargs["view"]
    assert isinstance(view, BookVisitView)
    assert view.url == "https://rent.591.com.tw/123"
    assert view.address == "中正區-忠孝東路"


@pytest.mark.asyncio
async def test_book_button_without_embed_replies_error():
    button = BookButton("123")
    interaction = MagicMock()
    interaction.message.embeds = []
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    assert "無法讀取物件資訊" in interaction.response.send_message.call_args.args[0]


def _confirm_interaction(visit_channel_id, channel=None, existing=None):
    interaction = MagicMock()
    interaction.user.mention = "@me"
    interaction.response.send_message = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    repo = interaction.client.repo
    repo.get_booked.return_value = existing or []
    repo.add_booked = MagicMock()
    repo.get_settings.return_value = MagicMock(visit_channel_id=visit_channel_id)
    interaction.client.get_channel.return_value = channel
    return interaction


def _view_with_selection():
    view = BookVisitView("123", "https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路")
    view.selected_date = "2026-06-28"
    view.selected_time = "15:00"
    return view


@pytest.mark.asyncio
async def test_confirm_persists_and_posts_embed_to_channel():
    channel = MagicMock()
    channel.send = AsyncMock()
    interaction = _confirm_interaction(visit_channel_id=246810, channel=channel)
    view = _view_with_selection()

    await view.confirm(interaction)

    interaction.client.repo.add_booked.assert_called_once()
    saved = interaction.client.repo.add_booked.call_args.args[0]
    assert isinstance(saved, BookedVisit)
    assert saved.visit_time == "2026-06-28 (日) 15:00"
    channel.send.assert_awaited_once()
    posted_embed = channel.send.call_args.kwargs["embed"]
    assert any(f.value == "2026-06-28 (日) 15:00" for f in posted_embed.fields)
    interaction.response.edit_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirm_without_channel_falls_back_to_ephemeral():
    interaction = _confirm_interaction(visit_channel_id=None)
    view = _view_with_selection()

    await view.confirm(interaction)

    interaction.client.repo.add_booked.assert_called_once()
    interaction.response.send_message.assert_awaited_once()
    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True
    assert interaction.response.send_message.call_args.kwargs.get("embed") is not None
    interaction.client.get_channel.assert_not_called()


@pytest.mark.asyncio
async def test_confirm_reschedule_notes_old_and_new_time():
    existing = [BookedVisit(
        listing_id="123",
        url="https://rent.591.com.tw/123",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time="2026-06-25 (四) 10:00",
    )]
    channel = MagicMock()
    channel.send = AsyncMock()
    interaction = _confirm_interaction(visit_channel_id=246810, channel=channel, existing=existing)
    view = _view_with_selection()

    await view.confirm(interaction)

    note = channel.send.call_args.kwargs["content"]
    assert "已更新" in note
    assert "2026-06-25 (四) 10:00" in note
    assert "2026-06-28 (日) 15:00" in note


@pytest.mark.asyncio
async def test_confirm_without_selection_prompts_and_does_not_persist():
    interaction = _confirm_interaction(visit_channel_id=246810, channel=MagicMock())
    view = BookVisitView("123", "https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路")

    await view.confirm(interaction)

    assert "請先選好" in interaction.response.send_message.call_args.args[0]
    interaction.client.repo.add_booked.assert_not_called()
```

- [ ] **Step 8: 跑測試確認失敗→通過**

Run: `py -m pytest tests/system/test_book_visit_flow.py -v`
Expected: PASS（四個確認情境 + 兩個按鈕情境）

- [ ] **Step 9: Commit**

```bash
git add views/listing_view.py tests/unit/test_listing_view.py tests/system/test_book_visit_flow.py
git commit -m "feat: add 已約看房 button and date/time picker view with channel posting"
```

---

## Task 5: 組裝層 — 註冊 `BookButton` DynamicItem

**Files:**
- Modify: `main.py`
- Test: `tests/system/test_main_assembly.py`

**Interfaces:**
- Consumes: `views.listing_view.BookButton`、`build_listing_view`（Task 4）

- [ ] **Step 1: 改既有 view 組裝測試 + 加 import**

把 `tests/system/test_main_assembly.py` 的 `test_listing_view_has_both_buttons` 改名並擴充：

```python
def test_listing_view_has_favorite_visit_and_book_buttons():
    from views.listing_view import BookButton, FavoriteButton, VisitButton, build_listing_view
    view = build_listing_view("1")
    types = {type(c) for c in view.children}
    assert FavoriteButton in types
    assert VisitButton in types
    assert BookButton in types
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `py -m pytest tests/system/test_main_assembly.py -v`
Expected: FAIL（`build_listing_view` 已含 BookButton，但若 Task 4 已合併則此步可能直接過；主要目的是鎖定組裝層 import 不漏）

> 註：`test_listing_view_has_favorite_visit_and_book_buttons` 在 Task 4 完成後即會通過；本 task 真正的新增是 `main.py` 的 DynamicItem 註冊（無法用單元斷言驗證 `add_dynamic_items` 已呼叫，故以「`create_bot` 不拋例外且 `BookButton` 可被組裝」作為回歸保障）。

- [ ] **Step 3: 在 `main.py` 註冊 `BookButton`**

1. import 改為：

```python
from views.listing_view import BookButton, FavoriteButton, VisitButton
```

2. `setup_hook` 內，在 `bot.add_dynamic_items(VisitButton)` 之後加入：

```python
        bot.add_dynamic_items(BookButton)          # 註冊持久化已約看房按鈕
```

- [ ] **Step 4: 跑全套單元 + 系統測試**

Run: `py -m pytest tests/unit tests/system -v`
Expected: PASS（全綠）

- [ ] **Step 5: Commit**

```bash
git add main.py tests/system/test_main_assembly.py
git commit -m "feat: register BookButton dynamic item in bot setup_hook"
```

---

## 完成檢查清單（交付前）

- [ ] 全部 5 個 task 的 commit 完成（Conventional Commits）
- [ ] 新增/擴充檔案皆有 `from __future__ import annotations`、型別註記、模組層 logger，私有 helper 以 `_` 前綴
- [ ] `booked_visits` 向後相容（舊 `data.json` 載入補空陣列、不報錯）
- [ ] 單元 + 系統測試全綠：`py -m pytest tests/unit tests/system -v`
- [ ] `code-quality-audit` 評分，必要時 `code-quality-fix` 迭代至雙分 ≥ 90/100
- [ ] 手動驗證：實際 Discord 上按「✅ 已約看房」→ 選日期/時間 → 確認 → 預約頻道出現行程卡；同物件再記錄出現「已更新」標註

---

## Self-Review 紀錄

- **Spec coverage：** §1 流程→Task 4；§2 決策（按鈕/下拉/14 天/整點/upsert 改期/貼頻道）→Task 1-5；§3 架構表逐檔對應 Task 1-5；§4 資料模型→Task 1-2；§5 行程卡→Task 3（embed）+Task 4（貼送）；§6 錯誤處理（無 embed / 未選齊 / 無頻道 / 發送失敗 / 改期 / 逾時 timeout=300）→Task 4；§7 測試三層→各 task 測試 + 手動驗證。
- **Spec 微調：** spec §3「元件邊界」稱 visit_record「無 Discord 依賴」，但 `build_booked_embed` 需 `discord.Embed`（屬純資料建構、非 I/O，且既有 `notifier`/測試皆 import discord）。以「無 I/O」為準，`build_booked_embed` 置於 `services/visit_record.py`，與 spec §3 檔案表一致。
- **Placeholder scan：** 無 TBD/TODO；每個 code step 均含完整程式碼與測試碼。
- **Type consistency：** `BookedVisit` 欄位、`is_booked/add_booked/get_booked` 簽章、`build_*`/`format_visit_time` 回傳型別、`BookVisitView.confirm`/`selected_date`/`selected_time` 在 Task 1-5 間一致。
