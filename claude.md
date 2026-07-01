# 開發方法論與工程規範 Playbook

> **本文件的讀者**：其他專案的 Claude AI 助手。
> **目的**：讓你在閱讀後能立即理解本團隊的開發節奏、框架與規範，並依此指導其他開發者。
> **抓大放小**：本文聚焦「開發框架」與「核心規範」，不深入個別函式的實作細節。

---

## ⚠️ 環境前提（最優先規則）

本專案在 **Windows + PowerShell** 環境執行，且系統的 Python 啟動器是 `py`，**不是** `python`。

| 規則 | 正確 | 錯誤 |
|------|------|------|
| 執行程式 | `py main.py` | ~~`python main.py`~~ |
| 執行測試 | `py -m pytest tests/unit tests/system -v` | ~~`python -m pytest ...`~~ |
| 任何 CLI 呼叫 | 一律用 `py` | ~~`python` / `python3`~~ |

> **這是不可違反的硬規則**：所有指令、文件範例、給開發者的指示，凡呼叫 Python 一律使用 `py`。
> Shell 為 PowerShell：用 `$env:VAR`（非 `$VAR`）、`$null`（非 `/dev/null`）、反引號續行。

---

## 1. 開發框架與流程（Development Framework & Workflow）

### 開發方法

採用 **規格驅動 + 測試驅動（Spec-Driven + TDD）** 的混合式流程，由 **superpowers 技能體系**貫穿。每個功能都走「**先想清楚 → 寫下規格 → 拆成計畫 → 紅綠循環實作**」的節奏，而非直接動手寫碼。

### 核心開發節奏與儀式

功能開發遵循固定的四階段管線：

| 階段 | 產物 | 對應技能 / 位置 |
|------|------|------------------|
| 1. 探索需求（Brainstorm） | 釐清意圖與設計取捨 | `superpowers:brainstorming` |
| 2. 設計規格（Spec） | `docs/superpowers/specs/YYYY-MM-DD-*.md` | 含 Overview、資料來源、架構變更、錯誤處理表 |
| 3. 實作計畫（Plan） | `docs/superpowers/plans/YYYY-MM-DD-*.md` | `superpowers:writing-plans`，逐步 checkbox |
| 4. 執行（TDD） | 程式碼 + 測試 | `superpowers:executing-plans` / `subagent-driven-development` |

**儀式重點：**
- **規格先行**：每個 spec 標註 `Status: Approved` 才進入計畫階段。
- **計畫即腳本**：plan 以 `- [ ]` 逐步列出，每一步都對應「寫失敗測試 → 跑紅 → 實作 → 跑綠 → commit」的循環。
- **完成檢查清單**：每份 plan 結尾有「完成檢查清單」，全部打勾才算交付。
- **品質閘門**：交付後以 `code-quality-audit` 評分，必要時用 `code-quality-fix` 迭代至 **品質與測試雙分數 ≥ 90/100**。

---

## 2. 分支策略與 Git 工作流（Branching Strategy & Git Workflow）

### 工作流

採 **以 `main` 為主幹的輕量分支流（GitHub Flow 風格）**。功能在短生命週期分支上開發，完成後合回 `main`。

### 核心規範

| 項目 | 規範 |
|------|------|
| 主幹分支 | `main`（PR 預設目標分支） |
| 分支起點 | 一律從 `main` 切出功能分支再開工，不直接在主幹改動 |
| Commit 訊息 | **Conventional Commits**：`feat:`、`fix:`、`test:`、`docs:`、`chore:` |
| Commit 粒度 | 一個 plan step = 一次 commit，訊息描述該步成果 |
| 合併前提 | 相關測試全綠（`py -m pytest tests/unit tests/system -v`） |
| Hooks / 簽章 | 不得擅自 `--no-verify` 或跳過簽章；hook 失敗應修根因 |

**Commit 訊息範例（取自實際歷史）：**
```
feat: add banlist cache and monthly refresh task to YgoCog
fix: add User-Agent header to bypass 403 on YGOProDeck API
test: add integration tests for real API konami_id and banlist lookup
docs: add code-quality-fix skill design spec and implementation plan
```

---

## 3. 架構與設計規範（Architecture & Design Principles）

### 核心架構風格

**分層 Clean Architecture**，依賴方向由外向內，透過抽象介面解耦：

```
main.py            ← 組裝層（DI 注入，啟動入口）
   │
cogs/              ← 應用層（Discord 指令邏輯，一個功能一個 Cog）
   │
views/             ← 介面層（Discord UI 元件：按鈕、下拉選單）
   │
repository/        ← 資料存取層
   ├── base.py     ← 抽象介面（BotRepository ABC）
   └── json_repo.py← 具體實作（可替換為 SQLite 等）
```

### 核心設計原則

| 原則 | 落實方式 |
|------|----------|
| **依賴反轉（DIP）** | `repository/base.py` 以 `ABC` 定義介面；上層只依賴抽象。實作可替換（JSON → SQLite）而不動上層碼 |
| **依賴注入（DI）** | 在 `main.py` 建立 `repo` 後注入 `bot.repo`，各 Cog 透過 `self.repo` 使用，不自行 new |
| **關注點分離** | I/O 留在 repository，UI 留在 views，外部 API 呼叫留在對應 Cog；views 不得直接讀寫檔案 |
| **單一職責（SRP）** | 一個 Cog 負責一組相關指令；helper 函式各做一件事 |
| **開放封閉（OCP）** | 新功能 = 新增一個 Cog 檔 + `main.py` 加一行 `add_cog`，不改既有碼 |
| **無魔術值** | 常數具名化（如 `_BANLIST_REFRESH_DAY`、`_STATUS_DETAIL_TIMEOUT`） |

### 外部整合與錯誤處理規範

- 外部 API 用 stdlib（`urllib.request`）+ `asyncio.to_thread` 包同步呼叫，避免阻塞事件迴圈。
- 每個 spec 必須含一張**錯誤處理表**，明列各失敗情境的處理（如：HTTP 失敗 → fallback 本地檔 → 空快取）。
- 例外處理用**具體型別**（`discord.NotFound`、`json.JSONDecodeError`）；寬泛的 `except Exception` 必須搭配 `logger.exception()`，不可默默吞例外。

---

## 4. 代碼品質與測試規範（Code Quality & Testing Standards）

### 程式碼品質標準

以 `code-quality-audit` 技能進行**雙軸百分制**評分（程式碼品質 / 測試品質各 100 分），報告寫入 `docs/report.md`，並以**繁體中文**撰寫。

**程式碼品質維度：**

| 軸 | 評分項目 |
|----|----------|
| Clean Code（60） | 命名意圖、單一職責、DRY、函式大小、無魔術值、錯誤處理 |
| 架構設計（40） | 關注點分離、耦合與依賴、凝聚性、抽象品質 |

- 通用慣例：型別註記（含 `from __future__ import annotations`）、模組層 logger、helper 以 `_` 前綴標示私有。
- 品質閘門：`code-quality-fix` 會自動迭代修復，直到**品質與測試雙分數皆 ≥ 90/100**，過程不需人工介入（唯一確認點是選定修復清單）。

### 測試策略

採 **三層測試金字塔 + 回歸測試**，並嚴守 **FIRST 原則**：

| 層級 | 路徑 | 範圍 | 是否需網路 |
|------|------|------|------------|
| 單元測試 | `tests/unit/` | 單一函式/元件，全 mock | 否 |
| 整合測試 | `tests/integration/` | 打真實外部 API | **是** |
| 系統測試 | `tests/system/` | 端到端，只 mock Discord 邊界 | 否 |
| 回歸測試 | 散落各層 | 以 `test_regression_*` 前綴標示已知 bug 補丁 | 視層級 |

**核心規範：**
- **TDD 紅綠循環**：先寫失敗測試 → 確認紅 → 實作 → 確認綠（見 `superpowers:test-driven-development`）。
- **FIRST**：Fast（用 mock / `tmp_path`，無 sleep）、Isolated（`monkeypatch.chdir` / `setattr` 隔離環境）、Repeatable（無時間/環境依賴，用固定常數）、Self-validating、Timely。
- **測行為而非實作**：assert 驗證實際輸出內容，而非僅 `assert_called_once()` 的呼叫次數。
- **測試命名描述情境**：名稱要講清楚「情境 + 預期結果」。

**日常指令：**
```powershell
# 日常開發（不需網路）
py -m pytest tests/unit tests/system -v

# 全套（含整合測試，需網路）
py -m pytest -v

# 只跑整合測試
py -m pytest tests/integration -v
```



