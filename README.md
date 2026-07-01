# 591 租屋通知 Discord Bot

一個自動爬取 [591 租屋網](https://rent.591.com.tw/) 搜尋結果、把新上架物件推播到 Discord 頻道的機器人。支援多組搜尋網址、Google 通勤時間計算與篩選、一鍵收藏，全部以 Slash 指令操作。

> 本專案為原 Node.js 版本的 **Python 重寫版**，採分層 Clean Architecture，並以規格驅動 + TDD 開發。

---

## ✨ 功能特色

| 功能 | 說明 |
|------|------|
| 🏠 **自動爬取 591** | 以 Playwright（headless Chromium）定時爬取搜尋結果頁，擷取標題、租金、地址、坪數與縮圖 |
| 🔔 **新物件推播** | 只推播尚未看過的新物件，避免重複洗版（以 `seen_ids` 去重） |
| 🚶 **通勤時間計算** | 透過 Google Distance Matrix API 計算到工作地址的步行 / 大眾運輸 / 自行車時間 |
| 🎯 **通勤上限篩選** | 可為各交通模式設定分鐘上限；只有「所有已設上限模式皆超時」才會過濾掉（OR 邏輯） |
| ⭐ **一鍵收藏** | 每則通知附「收藏」按鈕，按下後轉發到指定收藏頻道（持久化按鈕，重啟後仍可用） |
| 🔗 **多搜尋網址** | 可同時追蹤多組 591 搜尋條件，跨網址自動去重 |
| ⏱️ **可調排程** | 背景檢查間隔可由指令動態調整 |
| 💾 **零資料庫** | 所有狀態存於單一 `data.json`，讀檔失敗自動退回空狀態並容忍舊格式 |

---

## 🏗️ 架構

採分層 Clean Architecture，依賴方向由外向內，透過抽象介面解耦：

```
main.py                ← 組裝層：建立 Bot、注入 repo、載入 Cog
   │
cogs/rent_cog.py       ← 應用層：Slash 指令 + 背景排程
   │
views/listing_view.py  ← 介面層：Discord UI（收藏按鈕）
   │
services/              ← 服務層
   ├── scraper.py       ← Playwright 爬取 591
   ├── commute.py       ← Google Distance Matrix 通勤查詢
   ├── filtering.py     ← 通勤上限篩選邏輯
   └── notifier.py      ← 組裝並發送 Discord embed
   │
repository/            ← 資料存取層
   ├── base.py          ← 抽象介面 BotRepository (ABC)
   └── json_repo.py     ← JSON 檔具體實作（可替換為 SQLite 等）
   │
models.py              ← 資料模型：Listing / CommuteDurations / Settings
config.py              ← 設定常數與環境變數讀取（SSOT）
```

**設計原則**：依賴反轉（repo 以 ABC 定義，上層只依賴抽象）、依賴注入（`main.py` 注入 `bot.repo`）、關注點分離（I/O 留在 repository、UI 留在 views、外部 API 留在 services）。

---

## 🚀 安裝與啟動

> ⚠️ 本專案在 **Windows + PowerShell** 環境開發，Python 啟動器為 `py`（非 `python`）。

### 1. 安裝相依套件

```powershell
py -m pip install -r requirements.txt
py -m playwright install chromium
```

### 2. 設定環境變數

複製 `.env.example` 為 `.env` 並填入金鑰：

```dotenv
DISCORD_TOKEN=你的_discord_bot_token
GOOGLE_API_KEY=你的_google_distance_matrix_key
```

| 變數 | 必填 | 用途 |
|------|------|------|
| `DISCORD_TOKEN` | ✅ | Discord Bot Token（未設定會啟動失敗） |
| `GOOGLE_API_KEY` | 選填 | Google Distance Matrix 金鑰；未設定則停用通勤計算，所有物件照常推播 |

### 3. 啟動

```powershell
py main.py
```

啟動後 Bot 會自動同步 Slash 指令並開始背景排程。

---

## 🎮 指令一覽

所有指令皆為 Slash 指令，回覆僅自己可見（ephemeral）。

| 指令 | 說明 |
|------|------|
| `/設定通知頻道` | 把目前頻道設為新物件通知頻道 |
| `/設定收藏頻道` | 把目前頻道設為收藏頻道 |
| `/新增搜尋網址 url:<591 搜尋頁網址>` | 新增一組追蹤的搜尋條件 |
| `/移除搜尋網址 url:<網址>` | 移除一組搜尋條件 |
| `/列出搜尋網址` | 列出目前所有搜尋網址 |
| `/設定工作地址 地址:<地址>` | 設定通勤計算的目的地 |
| `/設定通勤上限 模式:<walking/transit/bicycling> 分鐘:<n>` | 設定某模式分鐘上限（`0` = 不限） |
| `/設定排程間隔 分鐘:<n>` | 調整背景檢查間隔（最小 1 分鐘） |
| `/狀態` | 顯示目前所有設定 |
| `/立即檢查` | 手動觸發一次爬取流程 |
| `/啟動排程` ／ `/停止排程` | 啟動 / 停止背景檢查迴圈 |

### 典型設定流程

1. 在通知頻道執行 `/設定通知頻道`
2. 在收藏頻道執行 `/設定收藏頻道`
3. `/新增搜尋網址` 貼上你在 591 篩好條件的搜尋結果頁網址
4. （選用）`/設定工作地址` 與 `/設定通勤上限` 開啟通勤篩選
5. `/立即檢查` 驗證，或等待排程自動推播

---

## 🔍 通勤篩選邏輯

通勤篩選採 **OR 邏輯**，避免過度過濾：

- 只有當**所有已設定上限的模式都超時**時，物件才會被略過。
- 任一模式在上限內、或某模式查詢失敗（視為未檢查）、或通勤未啟用，皆會照常推播。
- 通勤結果會以「地址」為 key 快取於 `data.json`，相同地址不重複呼叫 Google API。

---

## 🧪 測試

採三層測試金字塔 + 回歸測試，嚴守 FIRST 原則。

```powershell
# 日常開發（不需網路，全 mock）
py -m pytest tests/unit tests/system -v

# 全套（含整合測試，需網路與環境變數）
py -m pytest -v

# 只跑整合測試（打真實 591 / Google API）
py -m pytest tests/integration -v
```

| 層級 | 路徑 | 範圍 | 需網路 |
|------|------|------|--------|
| 單元測試 | `tests/unit/` | 單一函式 / 元件，全 mock | 否 |
| 整合測試 | `tests/integration/` | 打真實外部 API | 是 |
| 系統測試 | `tests/system/` | 端到端，只 mock Discord 邊界 | 否 |
| 回歸測試 | 散落各層 | 以 `test_regression_*` 前綴標示 | 視層級 |

> 最新品質審核：程式碼品質 **95/100**、測試品質 **97/100**（見 [docs/report.md](docs/report.md)）。

---

## 📁 資料儲存（`data.json`）

單一 JSON 檔保存所有狀態，結構如下：

```jsonc
{
  "settings": {
    "search_urls": [],
    "work_address": null,
    "max_minutes": { "walking": null, "transit": null, "bicycling": null },
    "interval_minutes": 30,
    "notify_channel_id": null,
    "favorite_channel_id": null
  },
  "seen_ids": [],         // 已推播過的物件 id
  "commute_cache": {},    // 地址 → 通勤時間快取
  "favorited_ids": []     // 已收藏的物件 id
}
```

讀檔失敗或格式不符會自動退回空狀態；亦容忍舊版「純陣列」格式（視為 `seen_ids`）。

---

## 🛠️ 技術棧

- **Python 3.10+**（使用 `X | Y` 型別語法、`from __future__ import annotations`）
- [discord.py](https://github.com/Rapptz/discord.py) ≥ 2.4 — Slash 指令與持久化 UI 元件
- [Playwright](https://playwright.dev/python/) ≥ 1.40 — headless Chromium 爬蟲
- [python-dotenv](https://github.com/theskumar/python-dotenv) — 環境變數
- Google Distance Matrix API — 通勤時間（以 stdlib `urllib` + `asyncio.to_thread` 非阻塞呼叫）
- pytest / pytest-asyncio — 測試

---

## 📐 開發規範

本專案的開發節奏、分支策略、架構與測試規範詳見 [CLAUDE.md](CLAUDE.md)。重點：

- **規格驅動 + TDD**：先寫 spec → 拆計畫 → 紅綠循環實作。
- **分支流**：以 `main` 為主幹，功能在短生命週期分支開發，Conventional Commits。
- **品質閘門**：交付後以 `code-quality-audit` 評分，迭代至品質與測試雙分數 ≥ 90/100。
</content>
</invoke>
