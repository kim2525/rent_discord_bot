from __future__ import annotations

import asyncio
import logging
import re

from models import Listing

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

_GOTO_TIMEOUT_MS = 60_000        # 導頁（networkidle）最長等待
_SELECTOR_TIMEOUT_MS = 30_000    # 等待物件列表選擇器出現
_SETTLE_SECONDS = 3              # 選擇器出現後讓 lazy-load 圖片穩定的緩衝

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

# 詳情頁只負責把可見文字撈回來；LINE ID 的辨識交給 Python 端 _extract_line_id_from_text（可單元測試）
_PAGE_TEXT_JS = "() => document.body ? document.body.innerText : ''"

# LINE ID 辨識樣式（依多筆真實物件歸納，由強到弱）：
#  1. LINE/line/賴 後接「ID」標籤；中間容許少量非英數字（如「聯絡」），冒號前後與 ID 間可有空白，
#     並略過全形/半形括號 【［ 後再擷取 id token。涵蓋：
#       "LINE ID :@search234"、"LINE ID：【@RENCO】"、"請加line聯絡  ID:0939065196"
#  2. 一般「ID：xxx」標籤（無 LINE 前綴時的備援）。
#  3. 「賴 / 加賴 / 官方賴：xxx」形式。
_LINE_ID_TOKEN = r"(@?[A-Za-z0-9_.\-]{2,40})"
_LINE_ID_PATTERNS = (
    re.compile(rf"(?:LINE|line|賴)[^A-Za-z0-9]{{0,8}}ID\s*[:：]?\s*[【\[（(]?\s*{_LINE_ID_TOKEN}", re.IGNORECASE),
    re.compile(rf"\bID\s*[:：]\s*[【\[（(]?\s*{_LINE_ID_TOKEN}"),
    re.compile(rf"(?:加|官方)?賴\s*[:：]?\s*[【\[（(]?\s*{_LINE_ID_TOKEN}"),
)


def _extract_line_id_from_text(text: str | None) -> str | None:
    """從詳情頁可見文字中辨識房東 LINE ID；找不到回 None。"""
    if not text:
        return None
    for pattern in _LINE_ID_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1)
    return None

# 在瀏覽器 context 執行的解析腳本（沿用 Node 版邏輯）
_EXTRACT_JS = r"""
() => {
  const results = [];
  const seen = new Set();
  const linkEls = [...document.querySelectorAll('a[href]')]
    .filter(a => /^https:\/\/rent\.591\.com\.tw\/\d+$/.test(a.href));
  linkEls.forEach((linkEl) => {
    const href = linkEl.href;
    const m = href.match(/\/(\d+)$/);
    const id = m ? m[1] : null;
    if (!id || seen.has(id)) return;
    seen.add(id);
    const container = linkEl.closest('.recommend-ware, .item, li') || linkEl.parentElement;
    const titleEl = container.querySelector('[class*="title"], h3, h4, a.link');
    const priceEl = container.querySelector('[class*="price"]');
    const spanAreaEl = container.querySelector('span.area');
    const inlineRows = [...container.querySelectorAll('div.inline-flex-row')];
    const sizeEl = spanAreaEl ||
      inlineRows.find(el => /^\d+(\.\d+)?\s*坪$/.test(el.textContent.trim()));
    let addrEl;
    if (spanAreaEl) {
      addrEl = spanAreaEl.previousElementSibling;
    } else {
      addrEl = inlineRows.find(el => /[區縣市]-/.test(el.textContent.trim())) ||
        container.querySelector('[class*="address"]');
    }
    let addrText = '';
    if (addrEl) {
      const childSpans = [...addrEl.querySelectorAll('span')];
      addrText = childSpans.length > 0
        ? childSpans[childSpans.length - 1].textContent.trim()
        : addrEl.textContent.trim();
    }
    // 591 縮圖為 lazy-load：真實網址在 data-src（其次 data-original），src 多為 SVG placeholder
    const imgEl = container.querySelector('img');
    let imageUrl = '';
    if (imgEl) {
      imageUrl = imgEl.getAttribute('data-src') ||
        imgEl.getAttribute('data-original') ||
        imgEl.getAttribute('src') || '';
    }
    if (!/^https?:\/\//.test(imageUrl)) imageUrl = '';  // 排除 data:image placeholder
    results.push({
      id,
      url: href,
      title: titleEl ? titleEl.textContent.trim() : '',
      price: priceEl ? priceEl.textContent.trim() : '',
      address: addrText,
      size: sizeEl ? sizeEl.textContent.trim() : '',
      image: imageUrl,
    });
  });
  return results;
}
"""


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


def _raw_to_listings(raw_items: list[dict]) -> list[Listing]:
    """將瀏覽器回傳的 raw dict 映射成 Listing，並以 id 去重（保留先出現者）。"""
    seen: set[str] = set()
    listings: list[Listing] = []
    for raw in raw_items:
        lid = raw.get("id")
        if not lid or lid in seen:
            continue
        seen.add(lid)
        listings.append(Listing.from_dict(raw))
    return listings


async def scrape_591(target_url: str) -> list[Listing]:
    """用 Playwright 開 headless Chromium 爬取單一搜尋網址。失敗回空陣列。"""
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    from playwright.async_api import async_playwright

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=_LAUNCH_ARGS,
            )
            try:
                page = await browser.new_page(user_agent=_USER_AGENT)
                await page.set_extra_http_headers({"Accept-Language": _ACCEPT_LANGUAGE})
                await page.add_init_script(_INIT_SCRIPT)
                await page.goto(target_url, wait_until="networkidle", timeout=_GOTO_TIMEOUT_MS)
                try:
                    await page.wait_for_selector(
                        ".recommend-ware, .item", timeout=_SELECTOR_TIMEOUT_MS
                    )
                except PlaywrightTimeoutError:
                    logger.info("[Scraper] 等待選擇器超時，嘗試繼續解析頁面...")
                await asyncio.sleep(_SETTLE_SECONDS)
                raw_items = await page.evaluate(_EXTRACT_JS)
            finally:
                await browser.close()
    except Exception as err:  # Playwright 啟動/導頁等整體失敗
        logger.exception("[Scraper] 爬蟲發生錯誤：%s", err)
        return []

    listings = _raw_to_listings(raw_items)
    logger.info("[Scraper] 共找到 %d 筆物件", len(listings))
    return listings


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
                page_text = await page.evaluate(_PAGE_TEXT_JS)
            finally:
                await browser.close()
    except Exception as err:  # 導頁/解析等整體失敗
        logger.exception("[Scraper] 抓取詳情頁 LINE 失敗：%s", err)
        return None

    return _normalize_line_id(_extract_line_id_from_text(page_text))
