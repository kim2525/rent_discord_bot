# 預約看房 LINE 連結功能 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 591 新物件通知 embed 上新增「📅 預約看房」按鈕，點擊後彈出方便時間 Modal，即時抓取房東 LINE 並回覆「加好友 + 帶入文字」兩個 LINE 連結與純文字模板。

**Architecture:** 沿用既有 DynamicItem 按鈕模式（同 `FavoriteButton`）新增 `VisitButton` + `VisitModal`；LINE 連結與模板組裝抽成純函式模組 `services/line_link.py`；詳情頁 LINE 抓取抽成 `services/scraper.scrape_listing_line`（on-demand）；新增 thin Cog `cogs/viewing_cog.py` 放 `/設定方便時間`。按鈕資料一律從訊息 embed 讀取，不新增持久化。

**Tech Stack:** Python 3、discord.py（app_commands / ui.DynamicItem / ui.Modal）、Playwright（async Chromium）、pytest。環境為 Windows + PowerShell，Python 啟動器為 `py`。

**規格來源：** `discord_bot/docs/superpowers/specs/2026-05-31-line-visit-appointment-link-design.md`（Approach A）

> **所有指令一律於 `discord_bot/` 目錄下、用 `py` 執行。** 例如 `py -m pytest tests/unit tests/system -v`。

---

## 檔案結構（File Structure）

| 檔案 | 職責 | 動作 |
|------|------|------|
| `config.py` | LINE URL base 常數、按鈕 custom_id 前綴 | 修改 |
| `models.py` | `Settings` 新增 `default_visit_time` | 修改 |
| `services/line_link.py` | 純函式：填模板、組 LINE 連結、組回覆訊息（無 I/O） | **新增** |
| `services/scraper.py` | `scrape_listing_line`（詳情頁抓 LINE）+ `_normalize_line_id` + 共用啟動常數 | 修改 |
| `views/listing_view.py` | `VisitButton` + `VisitModal` + `_extract_listing_fields`；`build_listing_view` 加按鈕 | 修改 |
| `cogs/viewing_cog.py` | `/設定方便時間` 指令 | **新增** |
| `main.py` | 註冊 `VisitButton`、載入 `viewing_cog` | 修改 |
| `repository/json_repo.py` | `_empty()` / `get_settings()` 納入 `default_visit_time` | 修改 |
| `debug/probe_listing_line.py` | 一次性 spike 探針（驗證可行性） | **新增（暫時）** |

---

## Task 0: 可行性 Spike — 驗證詳情頁能否抓到 LINE

> 對應規格 §5。這是**調查任務**，目的在「實作前先確認 591 詳情頁是否真有可抓的 LINE ID」，避免在不可行的前提上開發。產物是一支可丟棄的探針腳本與一段結論記錄。

**Files:**
- Create: `discord_bot/debug/probe_listing_line.py`（暫時性，spike 後可刪）

- [ ] **Step 1: 寫探針腳本**

`discord_bot/debug/probe_listing_line.py`：

```python
"""一次性 spike：載入單一 591 物件詳情頁，傾印可能含 LINE 的文字片段。
用法： py debug/probe_listing_line.py <591物件詳情頁網址>
spike 完成、結論記錄後可刪除本檔。"""
from __future__ import annotations

import asyncio
import sys


async def main(url: str) -> None:
    from playwright.async_api import async_playwright

    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            page = await browser.new_page(user_agent=ua)
            await page.goto(url, wait_until="networkidle", timeout=60_000)
            await asyncio.sleep(3)
            text = await page.evaluate("() => document.body ? document.body.innerText : ''")
        finally:
            await browser.close()

    print("===== 全文長度：", len(text))
    for line in text.splitlines():
        if any(k in line for k in ("LINE", "line", "賴", "ID")):
            print("[候選]", line.strip())


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
```

- [ ] **Step 2: 對一筆真實物件執行探針**

Run（替換成一筆真實的 591 物件詳情頁網址，例如從 `/列出搜尋網址` 結果頁點進去的物件）：
`py debug/probe_listing_line.py https://rent.591.com.tw/<某物件id>`

觀察輸出的 `[候選]` 行是否出現可辨識的 LINE ID。

- [ ] **Step 3: 記錄結論並決定走向**

把結論寫入規格檔結尾（在 `discord_bot/docs/superpowers/specs/2026-05-31-line-visit-appointment-link-design.md` 末追加一段「## Spike 結論（2026-05-31）」）：
- 若**抓得到** → 記下實際出現的關鍵字/格式（例如「LINE ID：xxx」「加賴 @xxx」），作為 Task 4 的 `_LINE_EXTRACT_JS` 比對依據；繼續後續 Task。
- 若**抓不到 / 需登入** → 記下現象，**停下來回報使用者**（規格 §5 約定需回頭調整，例如改電話 fallback），不要硬做。

- [ ] **Step 4: Commit 結論**

```powershell
git add discord_bot/debug/probe_listing_line.py discord_bot/docs/superpowers/specs/2026-05-31-line-visit-appointment-link-design.md
git commit -m "chore: add LINE detail-page feasibility spike and findings"
```

> ⛔ **Gate：** 只有在 Step 3 確認「抓得到」後，才往下進行 Task 1+。

---

## Task 1: config 常數

**Files:**
- Modify: `discord_bot/config.py`

- [ ] **Step 1: 新增常數**

在 `config.py` 既有常數區（`FAVORITE_CUSTOM_ID_PREFIX = "fav"` 之後）加入：

```python
VISIT_CUSTOM_ID_PREFIX = "visit"

# LINE URL scheme bases（見規格 §2）
LINE_ADD_FRIEND_BASE = "https://line.me/R/ti/p/"   # 之後接 percent-encoded LINE ID
LINE_SHARE_BASE = "https://line.me/R/share"        # ?text=<percent-encoded 模板>
```

- [ ] **Step 2: Commit**

```powershell
git add discord_bot/config.py
git commit -m "feat: add visit-button prefix and LINE URL base constants"
```

---

## Task 2: Settings 新增 `default_visit_time`

**Files:**
- Modify: `discord_bot/models.py`
- Modify: `discord_bot/repository/json_repo.py`
- Test: `discord_bot/tests/unit/test_json_repo.py`

- [ ] **Step 1: 寫失敗測試**

在 `tests/unit/test_json_repo.py` 末尾新增（若檔案無既有 import，沿用其既有風格 import `JsonRepository`）：

```python
def test_default_visit_time_defaults_to_none(tmp_path):
    repo = JsonRepository(str(tmp_path / "data.json"))
    assert repo.get_settings().default_visit_time is None


def test_update_and_read_back_default_visit_time(tmp_path):
    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(default_visit_time="本週六下午")
    assert repo.get_settings().default_visit_time == "本週六下午"


def test_default_visit_time_persists_across_reload(tmp_path):
    path = str(tmp_path / "data.json")
    JsonRepository(path).update_settings(default_visit_time="平日晚上 7 點後")
    assert JsonRepository(path).get_settings().default_visit_time == "平日晚上 7 點後"
```

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/unit/test_json_repo.py -k default_visit_time -v`
Expected: FAIL（`TypeError: ... unexpected keyword` 或 `AttributeError: default_visit_time`）

- [ ] **Step 3: 在 `models.py` 的 `Settings` 加欄位**

於 `Settings` dataclass 中（`favorite_channel_id` 之後）新增：

```python
    default_visit_time: str | None = None
```

- [ ] **Step 4: 在 `json_repo.py` 三處納入**

`_empty()` 的 `"settings"` dict 內（`"favorite_channel_id": None,` 之後）新增：

```python
                "default_visit_time": None,
```

`get_settings()` 的 `Settings(...)` 建構中（`favorite_channel_id=s["favorite_channel_id"],` 之後）新增：

```python
            default_visit_time=s.get("default_visit_time"),
```

> 用 `s.get(...)` 而非 `s[...]`，以相容沒有此欄位的舊 `data.json`。

- [ ] **Step 5: 跑測試確認綠**

Run: `py -m pytest tests/unit/test_json_repo.py -k default_visit_time -v`
Expected: PASS（3 passed）

- [ ] **Step 6: Commit**

```powershell
git add discord_bot/models.py discord_bot/repository/json_repo.py discord_bot/tests/unit/test_json_repo.py
git commit -m "feat: add default_visit_time setting with json persistence"
```

---

## Task 3: `services/line_link.py` 純函式

**Files:**
- Create: `discord_bot/services/line_link.py`
- Test: `discord_bot/tests/unit/test_line_link.py`

- [ ] **Step 1: 寫失敗測試**

`discord_bot/tests/unit/test_line_link.py`：

```python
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
```

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/unit/test_line_link.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'services.line_link'`）

- [ ] **Step 3: 實作 `services/line_link.py`**

```python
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
```

- [ ] **Step 4: 跑測試確認綠**

Run: `py -m pytest tests/unit/test_line_link.py -v`
Expected: PASS（6 passed）

- [ ] **Step 5: Commit**

```powershell
git add discord_bot/services/line_link.py discord_bot/tests/unit/test_line_link.py
git commit -m "feat: add line_link template and URL builders"
```

---

## Task 4: `scraper.scrape_listing_line` + `_normalize_line_id`

**Files:**
- Modify: `discord_bot/services/scraper.py`
- Test: `discord_bot/tests/unit/test_scraper.py`

- [ ] **Step 1: 寫失敗測試（針對純函式 `_normalize_line_id`）**

在 `tests/unit/test_scraper.py` 末尾新增：

```python
from services.scraper import _normalize_line_id


def test_normalize_returns_none_for_empty():
    assert _normalize_line_id(None) is None
    assert _normalize_line_id("   ") is None


def test_normalize_trims_whitespace():
    assert _normalize_line_id("  abc123  ") == "abc123"


def test_normalize_strips_label_before_colon():
    assert _normalize_line_id("LINE ID：shop99") == "shop99"
    assert _normalize_line_id("加賴: my_line") == "my_line"


def test_normalize_preserves_at_prefix_official_account():
    # spike 實測格式：擷取後為 "@search234"，@ 須保留（LINE 官方帳號）
    assert _normalize_line_id("@search234") == "@search234"
    assert _normalize_line_id("LINE ID :@search234") == "@search234"


def test_normalize_rejects_overlong_candidate():
    assert _normalize_line_id("x" * 51) is None
```

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/unit/test_scraper.py -k normalize -v`
Expected: FAIL（`ImportError: cannot import name '_normalize_line_id'`）

- [ ] **Step 3: 重構共用啟動設定 + 實作抓取**

在 `services/scraper.py`：

(a) 將既有 `scrape_591` 內聯的瀏覽器啟動參數與 init script 抽為模組常數（放在 `_SETTLE_SECONDS` 之後），並讓 `scrape_591` 改用它們（DRY）：

```python
_LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-blink-features=AutomationControlled",
    "--disable-dev-shm-usage",
]
_INIT_SCRIPT = (
    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
    "window.chrome = { runtime: {} };"
)
_ACCEPT_LANGUAGE = "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7"

_DETAIL_GOTO_TIMEOUT_MS = 60_000  # 詳情頁導頁逾時
_LINE_ID_MAX_LEN = 50             # 合理 LINE ID 長度上限

# 於瀏覽器 context 掃描詳情頁文字，找出最可能的 LINE ID（找不到回 null）
# 正則依 spike 結論修正：允許 "ID" 與冒號間有空白（真實格式為 "LINE ID :@search234"），並擷取 @ 前綴
_LINE_EXTRACT_JS = r"""
() => {
  const text = document.body ? document.body.innerText : '';
  const patterns = [
    /(?:LINE|line)\s*ID\s*[:：]?\s*(@?[A-Za-z0-9_.-]{2,40})/,
    /(?:加|官方)?賴\s*[:：]?\s*(@?[A-Za-z0-9_.-]{2,40})/,
  ];
  for (const re of patterns) {
    const m = text.match(re);
    if (m && m[1]) return m[1];
  }
  return null;
}
"""
```

> 把 `scrape_591` 中原本內聯的 `args=[...]`、init script 字串、`Accept-Language` 改成引用 `_LAUNCH_ARGS` / `_INIT_SCRIPT` / `_ACCEPT_LANGUAGE`，行為不變。

(b) 新增純函式 `_normalize_line_id`（放在 `_raw_to_listings` 附近）：

```python
def _normalize_line_id(raw: str | None) -> str | None:
    """清洗瀏覽器抓到的 LINE 候選字串；不合理則回 None。"""
    if not raw:
        return None
    candidate = raw.strip()
    for sep in ("：", ":"):
        if sep in candidate:
            candidate = candidate.rsplit(sep, 1)[-1].strip()
    if not candidate or len(candidate) > _LINE_ID_MAX_LEN:
        return None
    return candidate
```

(c) 新增 `scrape_listing_line`（放在 `scrape_591` 之後）：

```python
async def scrape_listing_line(url: str) -> str | None:
    """on-demand 開啟單一物件詳情頁，best-effort 取房東 LINE ID。任何失敗回 None。"""
    from playwright.async_api import async_playwright

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=_LAUNCH_ARGS)
            try:
                page = await browser.new_page(user_agent=_USER_AGENT)
                await page.set_extra_http_headers({"Accept-Language": _ACCEPT_LANGUAGE})
                await page.add_init_script(_INIT_SCRIPT)
                await page.goto(url, wait_until="networkidle", timeout=_DETAIL_GOTO_TIMEOUT_MS)
                await asyncio.sleep(_SETTLE_SECONDS)
                raw = await page.evaluate(_LINE_EXTRACT_JS)
            finally:
                await browser.close()
    except Exception as err:  # 導頁/解析等整體失敗
        logger.exception("[Scraper] 抓取詳情頁 LINE 失敗：%s", err)
        return None

    return _normalize_line_id(raw)
```

- [ ] **Step 4: 跑測試確認綠（含回歸：既有 scraper 測試不破）**

Run: `py -m pytest tests/unit/test_scraper.py -v`
Expected: PASS（既有 4 + 新增 4 = 8 passed）

- [ ] **Step 5: Commit**

```powershell
git add discord_bot/services/scraper.py discord_bot/tests/unit/test_scraper.py
git commit -m "feat: add on-demand detail-page LINE id scraper and normalizer"
```

---

## Task 5: `VisitButton` + `VisitModal` + embed 解析

**Files:**
- Modify: `discord_bot/views/listing_view.py`
- Test: `discord_bot/tests/unit/test_listing_view.py`

- [ ] **Step 1: 寫失敗測試（custom_id / regex / embed 解析 / view 含兩按鈕）**

在 `tests/unit/test_listing_view.py` 末尾新增：

```python
import discord

from views.listing_view import VisitButton, _extract_listing_fields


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
```

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/unit/test_listing_view.py -v`
Expected: FAIL（`ImportError: cannot import name 'VisitButton'`）

- [ ] **Step 3: 實作 `views/listing_view.py` 變更**

(a) 更新 import 區：

```python
from config import FAVORITE_CUSTOM_ID_PREFIX, VISIT_CUSTOM_ID_PREFIX
from services.line_link import build_visit_response
from services.scraper import scrape_listing_line
```

(b) 新增 embed 解析 helper（放在 `FavoriteButton` 之前）：

```python
_LISTING_URL_PREFIX = "🔗 "


def _extract_listing_fields(embed) -> tuple[str | None, str | None, str | None]:
    """從物件 embed 取出 (url, 租金, 地址)；取不到的回 None。"""
    url = None
    if embed.description and embed.description.startswith(_LISTING_URL_PREFIX):
        url = embed.description[len(_LISTING_URL_PREFIX):].strip()
    price = address = None
    for field in embed.fields:
        if "租金" in field.name:
            price = field.value
        elif "地址" in field.name:
            address = field.value
    return url, price, address
```

(c) 新增 `VisitModal` 與 `VisitButton`（放在 `FavoriteButton` 之後、`build_listing_view` 之前）：

```python
class VisitModal(discord.ui.Modal, title="預約看房"):
    """輸入方便時間後，抓房東 LINE 並回覆連結與模板。"""

    def __init__(self, url: str, price: str, address: str, default_time: str | None) -> None:
        super().__init__()
        self.url = url
        self.price = price
        self.address = address
        self.time_input = discord.ui.TextInput(
            label="方便時間",
            placeholder="例：本週六下午、平日晚上 7 點後",
            default=default_time or "",
            required=False,
            max_length=100,
        )
        self.add_item(self.time_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        line_id = await scrape_listing_line(self.url)
        content = build_visit_response(line_id, self.address, self.price, self.time_input.value)
        await interaction.followup.send(content, ephemeral=True)


class VisitButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{VISIT_CUSTOM_ID_PREFIX}:(?P<id>\d+)",
):
    """「📅 預約看房」按鈕：彈出方便時間 Modal。custom_id 內含 listing id。"""

    def __init__(self, listing_id: str) -> None:
        self.listing_id = listing_id
        super().__init__(
            discord.ui.Button(
                label="📅 預約看房",
                style=discord.ButtonStyle.secondary,
                custom_id=f"{VISIT_CUSTOM_ID_PREFIX}:{listing_id}",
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
        default_time = interaction.client.repo.get_settings().default_visit_time
        await interaction.response.send_modal(
            VisitModal(url, price or "(無租金)", address or "(無地址)", default_time)
        )
```

(d) `build_listing_view` 加入 `VisitButton`：

```python
def build_listing_view(listing_id: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(FavoriteButton(listing_id))
    view.add_item(VisitButton(listing_id))
    return view
```

- [ ] **Step 4: 跑測試確認綠**

Run: `py -m pytest tests/unit/test_listing_view.py -v`
Expected: PASS（既有 3 + 新增 5 = 8 passed）

- [ ] **Step 5: Commit**

```powershell
git add discord_bot/views/listing_view.py discord_bot/tests/unit/test_listing_view.py
git commit -m "feat: add VisitButton and VisitModal with embed field extraction"
```

---

## Task 6: `cogs/viewing_cog.py` — `/設定方便時間`

**Files:**
- Create: `discord_bot/cogs/viewing_cog.py`
- Test: `discord_bot/tests/system/test_viewing_cog.py`

- [ ] **Step 1: 寫失敗測試**

`discord_bot/tests/system/test_viewing_cog.py`：

```python
from unittest.mock import AsyncMock, MagicMock

import pytest

from cogs.viewing_cog import ViewingCog


@pytest.mark.asyncio
async def test_set_visit_time_writes_setting_and_replies():
    bot = MagicMock()
    bot.repo = MagicMock()
    cog = ViewingCog(bot)
    interaction = MagicMock()
    interaction.response.send_message = AsyncMock()

    # app_commands.Command 包裝後，實際邏輯在 .callback
    await cog.set_visit_time.callback(cog, interaction, "本週六下午")

    bot.repo.update_settings.assert_called_once_with(default_visit_time="本週六下午")
    interaction.response.send_message.assert_awaited_once()
    sent = interaction.response.send_message.call_args.args[0]
    assert "本週六下午" in sent
```

> 若專案 pytest 尚未啟用 asyncio 模式，先確認 `pytest.ini` 是否已含 `asyncio_mode = auto`（既有 commute/notifier 測試應已使用 async）。若否，於該測試檔頂端維持 `@pytest.mark.asyncio` 並確保已安裝 `pytest-asyncio`。

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/system/test_viewing_cog.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'cogs.viewing_cog'`）

- [ ] **Step 3: 實作 `cogs/viewing_cog.py`**

```python
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

logger = logging.getLogger(__name__)


class ViewingCog(commands.Cog):
    """預約看房相關設定指令。"""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def repo(self):
        return self.bot.repo

    @app_commands.command(name="設定方便時間", description="設定預約看房模板的預設方便時間")
    @app_commands.describe(時間="例：本週六下午、平日晚上 7 點後")
    async def set_visit_time(self, interaction: discord.Interaction, 時間: str):
        self.repo.update_settings(default_visit_time=時間)
        await interaction.response.send_message(
            f"已設定預設方便時間：{時間}", ephemeral=True
        )


async def setup(bot) -> None:
    await bot.add_cog(ViewingCog(bot))
```

- [ ] **Step 4: 跑測試確認綠**

Run: `py -m pytest tests/system/test_viewing_cog.py -v`
Expected: PASS（1 passed）

- [ ] **Step 5: Commit**

```powershell
git add discord_bot/cogs/viewing_cog.py discord_bot/tests/system/test_viewing_cog.py
git commit -m "feat: add ViewingCog with /設定方便時間 command"
```

---

## Task 7: `main.py` 組裝（註冊按鈕 + 載入 Cog）

**Files:**
- Modify: `discord_bot/main.py`
- Test: `discord_bot/tests/system/test_main_assembly.py`

- [ ] **Step 1: 寫失敗測試**

在 `tests/system/test_main_assembly.py` 末尾新增：

```python
def test_listing_view_has_both_buttons():
    from views.listing_view import FavoriteButton, VisitButton, build_listing_view
    view = build_listing_view("1")
    types = {type(c) for c in view.children}
    assert FavoriteButton in types
    assert VisitButton in types


def test_viewing_cog_module_exposes_setup():
    import cogs.viewing_cog as mod
    assert callable(mod.setup)
```

- [ ] **Step 2: 跑測試確認紅**

Run: `py -m pytest tests/system/test_main_assembly.py -v`
Expected: 新增兩項可能已 PASS（因 Task 5/6 已建立模組）；若 import 失敗則 FAIL。先跑確認狀態。

> 此 Task 的重點是 `main.py` 真正在啟動時註冊/載入。`setup_hook` 需登入才能完整執行，難在單元層斷言；故以上兩測試守住「模組與 view 正確」，`main.py` 變更以人工 + 啟動驗證確認（Task 8）。

- [ ] **Step 3: 修改 `main.py`**

import 區改為：

```python
from views.listing_view import FavoriteButton, VisitButton
```

`setup_hook` 內，於 `bot.add_dynamic_items(FavoriteButton)` 之後新增兩行：

```python
        bot.add_dynamic_items(VisitButton)         # 註冊持久化預約看房按鈕
        await bot.load_extension("cogs.viewing_cog")
```

- [ ] **Step 4: 跑測試確認綠**

Run: `py -m pytest tests/system/test_main_assembly.py -v`
Expected: PASS（既有 2 + 新增 2 = 4 passed）

- [ ] **Step 5: Commit**

```powershell
git add discord_bot/main.py discord_bot/tests/system/test_main_assembly.py
git commit -m "feat: register VisitButton and load viewing_cog in main"
```

---

## Task 8: 系統測試 — 完整按鈕→Modal→送出流程

**Files:**
- Test: `discord_bot/tests/system/test_visit_flow.py`

- [ ] **Step 1: 寫測試（有 LINE / 無 LINE / 無 embed 三分支）**

`discord_bot/tests/system/test_visit_flow.py`：

```python
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

import views.listing_view as lv
from views.listing_view import VisitButton, VisitModal, _extract_listing_fields


def _make_listing_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🏠 591 新物件：套房",
        description="🔗 https://rent.591.com.tw/123",
    )
    embed.add_field(name="💰 租金", value="1.2萬", inline=True)
    embed.add_field(name="📍 地址", value="中正區-忠孝東路", inline=False)
    return embed


@pytest.mark.asyncio
async def test_button_opens_modal_with_default_time():
    button = VisitButton("123")
    interaction = MagicMock()
    interaction.message.embeds = [_make_listing_embed()]
    interaction.client.repo.get_settings.return_value = MagicMock(default_visit_time="本週六下午")
    interaction.response.send_modal = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_modal.assert_awaited_once()
    modal = interaction.response.send_modal.call_args.args[0]
    assert isinstance(modal, VisitModal)
    assert modal.url == "https://rent.591.com.tw/123"
    assert modal.address == "中正區-忠孝東路"
    assert modal.time_input.default == "本週六下午"


@pytest.mark.asyncio
async def test_button_without_embed_replies_error():
    button = VisitButton("123")
    interaction = MagicMock()
    interaction.message.embeds = []
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    assert "無法讀取物件資訊" in interaction.response.send_message.call_args.args[0]


@pytest.mark.asyncio
async def test_modal_submit_with_line_sends_both_links(monkeypatch):
    async def fake_scrape(url):
        return "shop99"
    monkeypatch.setattr(lv, "scrape_listing_line", fake_scrape)

    modal = VisitModal("https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路", "本週六下午")
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await modal.on_submit(interaction)

    interaction.response.defer.assert_awaited_once()
    content = interaction.followup.send.call_args.args[0]
    assert "https://line.me/R/ti/p/shop99" in content
    assert "https://line.me/R/share?text=" in content
    assert "中正區-忠孝東路" in content and "本週六下午" in content


@pytest.mark.asyncio
async def test_modal_submit_without_line_sends_not_found(monkeypatch):
    async def fake_scrape(url):
        return None
    monkeypatch.setattr(lv, "scrape_listing_line", fake_scrape)

    modal = VisitModal("https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路", None)
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await modal.on_submit(interaction)

    content = interaction.followup.send.call_args.args[0]
    assert "未提供 LINE" in content
    assert "line.me" not in content
```

- [ ] **Step 2: 跑測試確認綠（程式已於 Task 5 實作）**

Run: `py -m pytest tests/system/test_visit_flow.py -v`
Expected: PASS（4 passed）

> 若 `test_button_opens_modal_with_default_time` 因 `discord.ui.TextInput.default` 取值方式失敗，改斷言 `modal.time_input.default` 等同建構傳入值即可（discord.py 會原樣保存）。

- [ ] **Step 3: Commit**

```powershell
git add discord_bot/tests/system/test_visit_flow.py
git commit -m "test: cover visit button/modal flow incl. line-found and not-found branches"
```

---

## Task 9: 整合測試（需網路，可選）

**Files:**
- Modify: `discord_bot/tests/integration/test_scraper_live.py`

- [ ] **Step 1: 新增 live 測試**

在 `tests/integration/test_scraper_live.py` 末尾新增。沿用該檔既有慣例：用環境變數提供 URL + `skipif`（既有測試用 `TEST_591_URL`；此處用 `TEST_591_LISTING_URL` 指向「單一物件詳情頁」）。檔案頂端已 `import os` / `import pytest`，沿用即可：

```python
from services.scraper import scrape_listing_line

_LISTING_URL = os.getenv("TEST_591_LISTING_URL")


@pytest.mark.skipif(not _LISTING_URL, reason="需設定 TEST_591_LISTING_URL 環境變數")
@pytest.mark.asyncio
async def test_scrape_listing_line_returns_str_or_none():
    result = await scrape_listing_line(_LISTING_URL)
    assert result is None or isinstance(result, str)
```

- [ ] **Step 2: 跑整合測試（需網路）**

Run（PowerShell 先設環境變數指向一筆真實物件詳情頁）：
```powershell
$env:TEST_591_LISTING_URL = "https://rent.591.com.tw/<某物件id>"
py -m pytest tests/integration/test_scraper_live.py -k listing_line -v
```
Expected: PASS（不拋例外，回 `str` 或 `None`）；未設環境變數則 SKIP

- [ ] **Step 3: Commit**

```powershell
git add discord_bot/tests/integration/test_scraper_live.py
git commit -m "test: add live integration test for scrape_listing_line"
```

---

## Task 10: 全套驗證、清理與品質閘門

**Files:**
- Delete: `discord_bot/debug/probe_listing_line.py`（spike 探針，已不需要）

- [ ] **Step 1: 跑日常全套（不需網路）**

Run: `py -m pytest tests/unit tests/system -v`
Expected: 全綠（含既有所有測試 + 本計畫新增）

- [ ] **Step 2: 刪除 spike 探針**

```powershell
Remove-Item discord_bot/debug/probe_listing_line.py
git add -A discord_bot/debug
git commit -m "chore: remove one-off LINE feasibility spike script"
```

- [ ] **Step 3: 品質稽核**

以 `code-quality-audit` 技能評分；若任一軸 < 90，用 `code-quality-fix` 迭代至**程式碼品質與測試品質雙分數 ≥ 90/100**。報告以繁體中文寫入 `discord_bot/docs/report.md`。

- [ ] **Step 4: 最終 commit（若品質修復有變更）**

```powershell
git add -A discord_bot
git commit -m "docs: update code-quality report for 預約看房 feature"
```

---

## 完成檢查清單（交付前）

- [ ] Task 0 spike 完成並記錄可行性結論（抓不到則已回報、未硬做）
- [ ] `default_visit_time` 設定可寫入、讀回、跨重載持久化
- [ ] `services/line_link.py` 純函式單元測試全綠（含中文 percent-encoding）
- [ ] `scrape_listing_line` 失敗回 `None`、`_normalize_line_id` 邊界測試全綠
- [ ] `VisitButton` 出現在每筆物件 view，`VisitModal` 流程有/無 LINE 兩分支皆有系統測試
- [ ] `/設定方便時間` 指令測試通過
- [ ] `main.py` 已註冊 `VisitButton` 並載入 `viewing_cog`
- [ ] 新增/修改檔案皆有型別註記、模組層 logger，私有 helper 以 `_` 前綴
- [ ] `py -m pytest tests/unit tests/system -v` 全綠
- [ ] spike 探針已刪除
- [ ] `code-quality-audit` 雙分數 ≥ 90/100
- [ ] 每個 Task step 一次 commit（Conventional Commits）
