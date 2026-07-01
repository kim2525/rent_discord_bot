import os

import pytest

from services.scraper import scrape_591, scrape_listing_line

_URL = os.getenv("TEST_591_URL")
_LISTING_URL = os.getenv("TEST_591_LISTING_URL")


@pytest.mark.skipif(not _URL, reason="需設定 TEST_591_URL 環境變數")
@pytest.mark.asyncio
async def test_scrapes_real_591_listing_page():
    listings = await scrape_591(_URL)
    assert isinstance(listings, list)
    if listings:
        first = listings[0]
        assert first.id.isdigit()
        assert first.url == f"https://rent.591.com.tw/{first.id}"
        # id 去重：不應有重複物件
        ids = [x.id for x in listings]
        assert len(ids) == len(set(ids))
        # 標題與租金應被填入（非 dataclass 預設佔位字串）
        assert first.title and first.title != "(無標題)"
        assert first.price and first.price != "(無租金)"


@pytest.mark.skipif(not _LISTING_URL, reason="需設定 TEST_591_LISTING_URL 環境變數")
@pytest.mark.asyncio
async def test_scrape_listing_line_returns_str_or_none():
    result = await scrape_listing_line(_LISTING_URL)
    assert result is None or isinstance(result, str)
