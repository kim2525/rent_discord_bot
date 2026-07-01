# 預約看房 LINE 連結功能 — 設計規格

- **Date:** 2026-05-31
- **Status:** Draft
- **Feature branch base:** `main`（依分支策略，從 `main` 切出功能分支）

---

## 1. Overview（總覽）

在每筆 591 新物件通知的 Discord embed 上，除既有的「⭐ 收藏」按鈕外，新增「📅 預約看房」按鈕。使用者按下後：

1. 彈出 Discord Modal，預先帶入可設定的「方便時間」預設值，可當場修改。
2. 送出後，**即時（on-demand）** 開啟該物件的 591 詳情頁，抓取房東 LINE ID。
3. 若抓到 LINE ID → 以 ephemeral 訊息回覆：
   - ① 「加房東好友」連結
   - ② 「帶入文字」連結（點擊後 LINE 開啟、看房模板文字已填好）
   - ③ 純文字模板（方便複製）
4. 若抓不到 LINE ID → 回覆「此物件未提供 LINE，請改用電話或自行聯絡」。

所有回覆皆為 **ephemeral**（只有按鈕點擊者看得到），與本 Bot 其他互動回覆一致。

### 看房訊息模板

```
你好，請問是房東先生/小姐嗎？我在網路上看到您刊登的租屋資訊：
• 物件位置：{地址}
• 租金：{租金}

我對這個物件非常感興趣，本身有穩定的工作與收入，不菸不寵，生活習慣良好。
想預約時間看房，我方便的時間為：【{方便時間}】。
請問這幾天方便安排時間過去參觀嗎？再麻煩您回覆了，謝謝！
```

`{地址}`、`{租金}` 取自物件 embed；`{方便時間}` 取自 Modal 輸入。

---

## 2. 關鍵技術前提（LINE URL Scheme 限制）

依 [LINE 官方 URL scheme 文件](https://developers.line.biz/en/docs/messaging-api/using-line-url-scheme/)：

| 連結 | 行為 | 限制 |
|------|------|------|
| `https://line.me/R/share?text={percent-encoded text}` | 開啟 LINE 並**帶入文字** | 由使用者自行從好友清單選擇傳送對象，**無法**自動指向特定房東 |
| `https://line.me/R/ti/p/{percent-encoded LINE ID}` | 開啟特定帳號的**個人檔案/對話頁** | **無法**帶入文字 |

> **結論**：對「個人 LINE 帳號」而言，一個連結無法同時「指向房東」又「帶入文字」（只有 LINE 官方帳號可透過 `oaMessage` 兼得）。因此本功能採「**兩個連結都給**」：先用①加房東好友，再用②帶入文字後傳送。

---

## 3. 已確認的設計決策

| 決策點 | 選擇 |
|--------|------|
| 連結行為 | **兩個連結都給**：加好友連結 + 帶入文字連結（但只有抓到 LINE ID 時才提供，見下） |
| 抓取時機 | **on-demand**：只在按下「📅 預約看房」並送出 Modal 時，才開詳情頁抓 LINE |
| 抓不到 LINE ID | **只回覆查無**：「此物件未提供 LINE…」，不提供任何連結 |
| 方便時間來源 | **預設值 + Modal 可改**：以 `/設定方便時間` 設定預設值，Modal 預先填入、可當場修改 |
| 程式結構 | **Approach A**：沿用 DynamicItem 按鈕模式、新增 thin Cog，按鈕資料從 embed 讀取，不新增持久化 |

---

## 4. 架構變更（Architecture）

遵循專案分層 Clean Architecture 與 OCP（新功能 = 新增 Cog + `main.py` 加一行），盡量不動既有碼。

| 檔案 | 變更 |
|------|------|
| `config.py` | 新增 `VISIT_CUSTOM_ID_PREFIX = "visit"`；LINE URL base 常數（`LINE_ADD_FRIEND_BASE`、`LINE_SHARE_BASE`）；詳情頁爬取逾時常數 |
| `models.py` | `Settings` 新增 `default_visit_time: str \| None = None`，並於 `default()` 沿用；確認 `from_dict`/序列化相容 |
| `services/line_link.py` **(新)** | 純函式、無 I/O：`build_visit_template(address, price, visit_time) -> str`、`build_add_friend_url(line_id) -> str`、`build_share_url(text) -> str` |
| `services/scraper.py` | 新增 `scrape_listing_line(url) -> str \| None`：開詳情頁、best-effort 解析 LINE ID，任何失敗回 `None` |
| `views/listing_view.py` | 新增 `VisitButton`（DynamicItem，模式同 `FavoriteButton`）與 `VisitModal`；`build_listing_view` 加入 `VisitButton` |
| `cogs/viewing_cog.py` **(新)** | `/設定方便時間` slash 指令（寫入 `Settings.default_visit_time`） |
| `main.py` | `setup_hook` 內 `bot.add_dynamic_items(VisitButton)`；`await bot.load_extension("cogs.viewing_cog")` |

### 資料流（Data Flow）

```
新物件通知 embed（含 ⭐收藏 + 📅預約看房 兩按鈕）
        │ 使用者點 📅
        ▼
VisitButton.callback
  - 讀 interaction.message.embeds[0] → url / 租金 / 地址
  - 讀 settings.default_visit_time
  - interaction.response.send_modal(VisitModal(預填預設時間, 帶入 url/price/address))
        │ 使用者改時間並送出
        ▼
VisitModal.on_submit
  - interaction.response.defer(ephemeral=True)   # 爬蟲可能 >3s
  - line_id = await scrape_listing_line(url)      # asyncio，內部用 Playwright
  - if line_id:
        template = build_visit_template(address, price, visit_time)
        followup(ephemeral)：加好友連結 + 帶入文字連結 + 純文字模板
    else:
        followup(ephemeral)：「此物件未提供 LINE…」
```

> **按鈕資料來源**：沿用 `FavoriteButton` 既有做法，從 `interaction.message.embeds[0]` 取得物件資料（embed description 為 `🔗 {url}`、欄位含 `💰 租金`、`📍 地址`），不需新增持久化層。

---

## 5. LINE ID 抓取策略（feasibility risk）

`scrape_listing_line(url)`：

- 沿用既有 `scrape_591` 的 Playwright 啟動參數 / User-Agent / 反偵測 init script。
- 開啟物件詳情頁，等待內容穩定後，於瀏覽器 context 掃描「聯絡資訊區塊 + 可見文字」尋找 LINE ID。
- 候選比對樣式（best-effort）：`LINE ID`、`line:`、「賴」、「加賴」、`@xxx` 等；取第一個合理結果。
- **任何例外 / 逾時 / 找不到** → 回 `None`（以 `logger` 記錄，不拋出）。

> ⚠️ **可行性風險**：591 詳情頁是否真有「可被程式抓取」的 LINE ID 尚未驗證——聯絡資訊常需登入或 JS 動態載入，且許多房東只留電話。**實作計畫第一步必為 spike**：對一筆真實物件實測 `scrape_listing_line`，確認可行性後才續做其餘步驟。若 LINE 無法穩定取得，需回頭調整（例如改以電話 fallback）。

---

## 6. 錯誤處理表（Error Handling）

| 情境 | 處理 |
|------|------|
| 詳情頁載入失敗 / 逾時 / 解析例外 | `scrape_listing_line` 回 `None` → followup「此物件未提供 LINE…」；以 `logger.exception` 記錄 |
| 訊息無 embed 或欄位讀不到 | followup「無法讀取物件資訊，請重試」 |
| 抓到 LINE ID 但格式異常 | 仍嘗試組「加好友」連結（percent-encode）；帶入文字連結與純文字模板一律可用 |
| `default_visit_time` 未設定 | Modal 預設留空並顯示 placeholder 提示（如「例：本週六下午」） |
| Modal 方便時間留空送出 | 不阻擋；模板以空字串填入該欄（`【】`），仍正常產生連結 |
| 詳情頁需登入 / 反爬阻擋 | 同「載入失敗」，回 `None`，不嘗試繞過登入 |

例外處理一律使用具體型別（如 `discord.NotFound`、Playwright `TimeoutError`）；寬泛 `except Exception` 必搭配 `logger.exception()`。

---

## 7. 測試策略（Testing）

依三層金字塔 + 回歸測試，嚴守 FIRST。

### 單元測試 `tests/unit/`
- `test_line_link.py`：
  - `build_visit_template` 正確帶入地址/租金/時間，且輸出含模板固定語句。
  - `build_share_url` / `build_add_friend_url` 的 percent-encoding 正確（含**中文與全形符號**、`@` 前綴）。
  - 邊界：空白方便時間、含特殊字元的地址。
- `test_scraper.py`（擴充）：`scrape_listing_line` 的解析邏輯——mock `page.evaluate` 回傳，驗證能取出 LINE ID；mock 例外時回 `None`。
- `test_json_repo.py` / `test_models.py`（擴充）：`default_visit_time` 的 `update_settings` 寫入與讀回 round-trip、序列化相容。

### 系統測試 `tests/system/`
- 模擬「點按鈕 → 送出 Modal」流程：mock `scrape_listing_line` 與 Discord interaction，
  - **有 LINE** 分支：assert followup 內容**同時包含**加好友 URL、帶入文字 URL，且模板已填入地址/租金/時間。
  - **無 LINE** 分支：assert followup 為查無訊息、且不含任何 `line.me` 連結。
- `/設定方便時間` 指令：assert 設定被寫入、後續 Modal 預填該值。

### 整合測試 `tests/integration/`（需網路、可選）
- `test_scraper_live.py`（擴充）：對一筆真實 591 物件實跑 `scrape_listing_line`，驗證不拋例外並回傳 `str` 或 `None`（對應第 5 節 spike）。

### 回歸測試
- 視 spike 與實作期間發現的 bug，以 `test_regression_*` 前綴補測。

---

## 8. 非目標（Out of Scope / YAGNI）

- 不支援 LINE 官方帳號 `oaMessage`「一鍵同時指向+帶入」特例（除非 spike 發現房東多為 OA）。
- 不新增物件持久化（按鈕資料一律從 embed 讀）。
- 不做電話自動撥號 / 其他聯絡管道整合。
- 不在背景爬蟲階段預抓 LINE（維持 on-demand）。

---

## 9. 完成檢查清單（交付前）

- [ ] `scrape_listing_line` spike 完成並記錄可行性結論
- [ ] 新增/擴充檔案皆有型別註記與模組層 logger，私有 helper 以 `_` 前綴
- [ ] 單元 / 系統測試全綠：`py -m pytest tests/unit tests/system -v`
- [ ] `code-quality-audit` 評分，必要時 `code-quality-fix` 迭代至雙分 ≥ 90/100
- [ ] 每個 plan step 一次 commit（Conventional Commits）

---

## Spike 結論（2026-05-31）

對真實物件 `https://rent.591.com.tw/21278432` 實跑探針（`debug/probe_listing_line.py`）：

- **可行性：可行。** 詳情頁**無需登入**即可取得完整 `document.body.innerText`（約 2,758 字），聯絡資訊直接出現在可見文字中。
- **實際 LINE 格式：** 頁面出現 `LINE ID :@search234`（注意**冒號前有空格**、ID 帶 **`@` 前綴**，屬 LINE 官方帳號型）。亦有 `LINE聯絡`、`如未接聽請先加LINE`、`官方賴…` 等字樣。
- **對抓取的修正：** 原規劃正則 `...ID[:：]?\s*` 假設冒號緊接 `ID`，會**漏接** `ID :@search234`。修正為允許冒號前後皆有空白、並把 `@` 納入擷取：
  - 主樣式：`/(?:LINE|line)\s*ID\s*[:：]?\s*(@?[A-Za-z0-9_.-]{2,40})/` → 擷取 `@search234`
  - 備援樣式：`/(?:加|官方)?賴\s*[:：]?\s*(@?[A-Za-z0-9_.-]{2,40})/`
  - 加好友連結保留 `@`：`https://line.me/R/ti/p/@search234`（符合 LINE 官方帳號慣例）。
- **注意（ToS）：** 591 頁尾明文禁止網路爬蟲。本功能未改變專案既有的 591 爬取行為（`scrape_591` 已在做），風險與既有一致；僅在此記錄知會。
- **失效物件行為：** 已關閉/刪除的物件（如先前的 `21336515`）回傳「物件不存在」頁、無聯絡資訊；此情境下抓取回 `None`，對應「此物件未提供 LINE」。

> 結論：**通過可行性閘門，續做 Task 1+。** Task 4 的 `_LINE_EXTRACT_JS` 採用上述修正後的正則。

### 後續修正（2026-05-31，交付後實測更多物件）

合併後以更多真實物件實測，發現 LINE ID 在 591 上格式多樣，原本單一 spike 樣本的正則仍會漏接：

| 物件 | 頁面文字 | 重點 |
|------|----------|------|
| `21278432` | `LINE ID :@search234` | 冒號前空格、`@` 前綴 |
| `21265132` | `LINE ID：【@RENCO】` | ID 被**全形【】包住** |
| `21360072` | `請加line聯絡  ID:0939065196` | `line` 與 `ID` 間隔「聯絡」、ID 為**電話號碼**（無 `@`） |

**修正內容：**
- 將 LINE 辨識邏輯從**瀏覽器 JS 移到 Python**（`services.scraper._extract_line_id_from_text`），瀏覽器只負責回傳 `document.body.innerText`（`_PAGE_TEXT_JS`）。好處：辨識邏輯可單元測試、可加回歸測試。
- 採三段式 `_LINE_ID_PATTERNS`（由強到弱）：
  1. `(?:LINE|line|賴)[^A-Za-z0-9]{0,8}ID\s*[:：]?\s*[【\[（(]?\s*(@?[A-Za-z0-9_.\-]{2,40})`（IGNORECASE）——容許 LINE 與 ID 間少量非英數字、略過全形/半形括號。
  2. `\bID\s*[:：]\s*[【\[（(]?\s*(...)`（一般 ID 標籤備援）。
  3. `(?:加|官方)?賴\s*[:：]?\s*[【\[（(]?\s*(...)`（賴／加賴形式）。
- 三筆真實格式皆以回歸測試鎖定（`tests/unit/test_scraper.py` 的 `test_regression_extract_line_id_*` 等），並經 live 實測：`@search234` / `@RENCO` / `0939065196` 均正確擷取。
