# 已約看房記錄功能 — 設計規格

- **Date:** 2026-06-23
- **Status:** Draft
- **Feature branch base:** `main`（依分支策略，從 `main` 切出功能分支）

---

## 1. Overview（總覽）

現有「📅 預約看房」只負責「**聯絡房東**」（產生 LINE 連結與模板），並未記錄使用者實際與房東**約定好的看房時間**。本功能補上這段：在每筆物件訊息上新增「✅ 已約看房」按鈕，讓使用者約好之後用**下拉選單**選定看房日期與時間，記錄持久化到 `data.json`，並把一張「看房行程卡」貼到既有的**預約頻道**作為清單。

按鈕列由兩顆變三顆：

```
⭐ 收藏    📅 預約看房    ✅ 已約看房
```

### 使用者流程

1. 按「✅ 已約看房」。
2. Bot 以 **ephemeral**（只有點擊者看得到）訊息回覆一組選單：
   - 日期下拉：今天起未來 14 天，選項如「6/28 (日)」。
   - 時間下拉：10:00–22:00 每整點（共 13 個整點）。
   - 「✅ 確認記錄」按鈕。
3. 選好日期與時間後按「✅ 確認記錄」：
   - 持久化為一筆 `BookedVisit`（依 `listing_id` upsert）。
   - 把看房行程卡 embed 貼到**預約頻道**。
   - 若該物件先前已記錄過 → **改期**：覆寫舊時間、貼出更新後行程卡並提示「原 X → 新 Y」。

> **為何用下拉而非 Modal**：Discord Modal 內只能放文字框、無原生日期選擇器；要「用選的」必須改以 ephemeral 訊息搭配 Select 元件。代價是 Discord 每個 Select 上限 25 個選項（14 天日期與 13 個整點均在限制內）。

---

## 2. 已確認的設計決策

| 決策點 | 選擇 |
|--------|------|
| 觸發方式 | 物件訊息新增「✅ 已約看房」按鈕（沿用 DynamicItem 模式） |
| 時間輸入 | **用選的**：日期下拉 + 時間下拉 + 確認鈕（非 Modal、非自由文字） |
| 日期範圍 | 今天起 **未來 14 天** |
| 時間範圍 | **10:00–22:00，每整點**（13 個選項） |
| 持久化 | 存入 `data.json` 的 `booked_visits`，依 `listing_id` 防重複 |
| 重複記錄 | **允許改期**：同物件再記錄 → upsert 覆寫時間並重貼更新後行程卡 |
| 查看方式 | 行程卡貼到既有**預約頻道**（沿用 `visit_channel_id`），不另做指令 |
| 過去時段 | 日期下拉從今天起，不會選到過去日；當天的過去整點**不額外過濾**（可接受） |

---

## 3. 架構變更（Architecture）

遵循專案分層 Clean Architecture 與 OCP（新功能 = 新增元件 + 組裝層加一行），盡量不動既有碼。

| 檔案 | 變更 |
|------|------|
| `config.py` | 新增 `BOOK_CUSTOM_ID_PREFIX = "book"`、`VISIT_DATE_RANGE_DAYS = 14`、`VISIT_TIME_START_HOUR = 10`、`VISIT_TIME_END_HOUR = 22` |
| `models.py` | 新增 `BookedVisit` dataclass（含 `to_dict` / `from_dict`） |
| `repository/base.py` | 抽象介面新增 `is_booked(listing_id) -> bool`、`add_booked(visit: BookedVisit) -> None`（upsert）、`get_booked() -> list[BookedVisit]` |
| `repository/json_repo.py` | `_empty()` / `_load()` 新增 `booked_visits` 清單；實作上述三方法（`add_booked` 依 `listing_id` upsert） |
| `services/visit_record.py` **(新，純函式、無 I/O)** | `build_date_options(today, days)`、`build_time_options(start_hour, end_hour)`、`format_visit_time(date_str, time_str)`、`build_booked_embed(visit)` |
| `views/listing_view.py` | 新增 `BookButton`（DynamicItem，模式同 `FavoriteButton`）與 `BookVisitView`（兩個 `Select` + 確認 `Button`）；把現有 `VisitModal._resolve_visit_channel` 抽成**模組層共用函式** `_resolve_visit_channel(client)`，供 `VisitModal` 與 `BookVisitView` 共用；`build_listing_view` 加入 `BookButton` |
| `main.py` | `setup_hook` 內 `bot.add_dynamic_items(BookButton)` |

### 元件邊界與職責

- **`BookButton`**（持久化 DynamicItem，`timeout=None`）：唯一職責是讀 embed 物件資料、開啟 `BookVisitView`。survive 重啟，與 Favorite/Visit 按鈕一致。
- **`BookVisitView`**（ephemeral 暫時 View，`timeout=300`）：持有物件資料與目前選取值；管理兩個 Select 的選取狀態與確認鈕；確認時呼叫 repo 持久化、貼頻道。屬一次性互動流程，不需跨重啟持久化。
- **`services/visit_record.py`**：所有「日期/時間 → 選項 / 顯示字串 / embed」的純轉換邏輯集中於此，無 Discord 依賴、無 I/O，可完整單元測試。

### 資料流（Data Flow）

```
物件通知 embed（含 ⭐收藏 + 📅預約看房 + ✅已約看房 三按鈕）
        │ 使用者點 ✅已約看房
        ▼
BookButton.callback
  - 讀 interaction.message.embeds[0] → url / 租金 / 地址
  - 讀不到 → ephemeral「無法讀取物件資訊，請重試」
  - interaction.response.send_message(view=BookVisitView(...), ephemeral=True)
        │ 使用者選日期、選時間、按「✅ 確認記錄」
        ▼
BookVisitView confirm callback
  - 未選齊 → ephemeral「請先選好日期與時間」（不持久化）
  - visit_time = format_visit_time(date, time)             # 純函式
  - existed = repo.is_booked(listing_id)
  - repo.add_booked(BookedVisit(...))                       # upsert by listing_id
  - channel = _resolve_visit_channel(client)
  - if channel: channel.send(embed=build_booked_embed(...)); 編輯原 ephemeral 為「已記錄/已更新」
    else:       ephemeral 直接回行程卡（fallback）
```

> **按鈕資料來源**：沿用 `FavoriteButton` / `VisitButton` 既有做法，從 `interaction.message.embeds[0]` 取得 url / 租金 / 地址（embed description 為 `🔗 {url}`、欄位含 `💰 租金`、`📍 地址`），不需另建查詢層。`_extract_listing_fields` 已存在，直接重用。

---

## 4. 資料模型與持久化

```python
@dataclass
class BookedVisit:
    listing_id: str
    url: str
    address: str
    price: str
    visit_time: str          # 正規化字串，例 "2026-06-28 15:00"
    booked_by: str | None = None   # 記錄者顯示名稱 / mention
    created_at: str | None = None  # ISO 時戳（記錄/更新當下）
```

- 存入 `data.json` 的 `booked_visits` 陣列（與 `favorited_ids` 同層）。
- `JsonRepository._load()` 對缺少 `booked_visits` 的舊檔自動補空陣列（向後相容；同現有欄位合併寫法 `raw.get(...)`）。
- `add_booked`：以 `listing_id` 為鍵 upsert——存在則覆寫（改期），不存在則新增；寫檔。
- `is_booked`：`listing_id` 是否已存在。
- `get_booked`：回 `list[BookedVisit]`（保留供未來 `/看房清單` 擴充，本期不做指令）。

---

## 5. 看房行程卡（貼到預約頻道）

`build_booked_embed(visit)` 產生 embed（非 ephemeral，作為頻道內清單）：

```
✅ 已約看房
🕒 看房時間：2026-06-28 (日) 15:00
📍 地址：{address}      💰 租金：{price}
🔗 {url}
記錄者：{booked_by}
```

- 標題「✅ 已約看房」；改期情境另在頻道訊息 content 標註「（已更新：原 X → 新 Y）」。
- 看房時間顯示帶中文星期（由 `format_visit_time` 計算，例 `(六)`）。

---

## 6. 錯誤處理表（Error Handling）

| 情境 | 處理 |
|------|------|
| 訊息無 embed 或讀不到 url/租金/地址 | ephemeral「無法讀取物件資訊，請重試」，不開選單 |
| 沒選日期或沒選時間就按確認 | ephemeral「請先選好日期與時間」，不持久化、不貼頻道 |
| 未設預約頻道 / 找不到頻道 | 退回 ephemeral 直接顯示行程卡（與現有 `VisitModal` fallback 一致） |
| 貼預約頻道 `discord.DiscordException` | `logger.exception` 記錄後退回 ephemeral 行程卡 |
| 同物件已記錄（改期） | upsert 覆寫、重貼行程卡、提示「原 X → 新 Y」 |
| `BookVisitView` 逾時（5 分鐘未操作） | View 失效，使用者重按「✅ 已約看房」重來 |

例外一律以**具體型別**處理（`discord.DiscordException`、`discord.NotFound`、`ValueError`）；寬泛 `except Exception` 必搭配 `logger.exception()`，不默默吞例外。

---

## 7. 測試策略（Testing）

依三層金字塔 + 回歸測試，嚴守 FIRST（用固定「今天」常數避免時間依賴）。

### 單元測試 `tests/unit/`
- `test_visit_record.py`（新）：
  - `build_date_options(today, 14)`：回 14 筆、首筆為 today、label 含正確中文星期、value 為 `YYYY-MM-DD`。
  - `build_time_options(10, 22)`：回 13 筆整點、首 `10:00`、末 `22:00`。
  - `format_visit_time("2026-06-28", "15:00")` → `"2026-06-28 (日) 15:00"`（星期計算正確）。
  - `build_booked_embed(visit)`：title/欄位含看房時間、地址、租金、url。
- `test_json_repo.py`（擴充）：`add_booked` 新增與 **upsert 改期** round-trip；`is_booked` / `get_booked` 行為；缺 `booked_visits` 舊檔載入補空陣列（向後相容）。
- `test_models.py`（擴充）：`BookedVisit.to_dict` / `from_dict` round-trip、選填欄位預設值。

### 系統測試 `tests/system/`
- 模擬「按 ✅ → 選日期 → 選時間 → 確認」：mock Discord interaction 與 repo，assert
  - **有預約頻道**：repo 已持久化該筆、頻道收到含正確看房時間的 embed。
  - **無預約頻道**：走 ephemeral fallback、不丟例外。
  - **改期**：同 listing 第二次確認 → repo 仍為一筆且時間更新、頻道訊息含「已更新」標註。
  - **未選齊就確認**：不持久化、回提示訊息。

### 回歸測試
- 視實作期間發現的 bug 以 `test_regression_*` 前綴補測（如星期計算跨月、14 天邊界落在月底）。

---

## 8. 非目標（Out of Scope / YAGNI）

- 不做 `/看房清單` 指令（`get_booked` 先備好介面，本期不接指令）。
- 不做到期提醒 / 行事曆整合 / 通知。
- 不支援自然語言時間（「下午三點」屬現有「方便時間」自由文字領域）。
- 不過濾「今天的已過整點」。
- 不做取消 / 刪除已約記錄（本期只新增與改期）。

---

## 9. 完成檢查清單（交付前）

- [ ] 新增/擴充檔案皆有型別註記（含 `from __future__ import annotations`）與模組層 logger，私有 helper 以 `_` 前綴
- [ ] `booked_visits` 向後相容（舊 `data.json` 載入不報錯、補空陣列）
- [ ] 單元 / 系統測試全綠：`py -m pytest tests/unit tests/system -v`
- [ ] `code-quality-audit` 評分，必要時 `code-quality-fix` 迭代至雙分 ≥ 90/100
- [ ] 每個 plan step 一次 commit（Conventional Commits）
