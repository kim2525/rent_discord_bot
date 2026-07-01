import pytest

from models import CommuteDurations, Listing
from repository.json_repo import JsonRepository


class NoChannelBot:
    def __init__(self, repo):
        self.repo = repo

    def get_channel(self, _id):
        return None


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, *args, **kwargs):
        self.sent.append(kwargs)


class FakeBot:
    def __init__(self, repo, channel):
        self.repo = repo
        self._channel = channel

    def get_channel(self, _id):
        return self._channel


@pytest.mark.asyncio
async def test_run_check_sends_new_listing_and_marks_seen(tmp_path, monkeypatch):
    from cogs import rent_cog

    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(
        search_urls=["https://list"], notify_channel_id=42,
        work_address=None,
    )
    channel = FakeChannel()
    bot = FakeBot(repo, channel)

    async def fake_scrape(url):
        return [Listing(id="1", url="https://rent.591.com.tw/1", title="套房")]

    monkeypatch.setattr(rent_cog, "scrape_591", fake_scrape)

    cog = rent_cog.RentCog(bot)
    await cog.run_check()

    assert len(channel.sent) == 1
    assert repo.is_seen("1") is True


@pytest.mark.asyncio
async def test_run_check_skips_already_seen(tmp_path, monkeypatch):
    from cogs import rent_cog

    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(search_urls=["https://list"], notify_channel_id=42)
    repo.add_seen("1")
    channel = FakeChannel()
    bot = FakeBot(repo, channel)

    async def fake_scrape(url):
        return [Listing(id="1", url="https://rent.591.com.tw/1", title="套房")]

    monkeypatch.setattr(rent_cog, "scrape_591", fake_scrape)

    await rent_cog.RentCog(bot).run_check()
    assert channel.sent == []


@pytest.mark.asyncio
async def test_run_check_filters_out_when_all_commute_exceed(tmp_path, monkeypatch):
    from cogs import rent_cog

    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(
        search_urls=["https://list"], notify_channel_id=42,
        work_address="公司", max_minutes={"walking": 10, "transit": None, "bicycling": None},
    )
    channel = FakeChannel()
    bot = FakeBot(repo, channel)

    async def fake_scrape(url):
        return [Listing(id="2", url="https://rent.591.com.tw/2", title="遠的套房")]

    async def fake_commute(origin, dest, key):
        return CommuteDurations(walking="40 分鐘", transit=None, bicycling=None)

    monkeypatch.setattr(rent_cog, "scrape_591", fake_scrape)
    monkeypatch.setattr(rent_cog, "get_commute_durations", fake_commute)
    monkeypatch.setattr(rent_cog.config, "GOOGLE_API_KEY", "KEY")

    await rent_cog.RentCog(bot).run_check()
    assert channel.sent == []
    assert repo.is_seen("2") is True


@pytest.mark.asyncio
async def test_run_check_uses_cached_commute_without_calling_api(tmp_path, monkeypatch):
    from cogs import rent_cog

    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(
        search_urls=["https://list"], notify_channel_id=42,
        work_address="公司", max_minutes={"walking": 30, "transit": None, "bicycling": None},
    )
    repo.set_commute("大安區-信義路", CommuteDurations(walking="10 分鐘", transit=None, bicycling=None))
    channel = FakeChannel()
    bot = FakeBot(repo, channel)

    async def fake_scrape(url):
        return [Listing(id="3", url="https://rent.591.com.tw/3", title="套房", address="大安區-信義路")]

    async def boom_commute(origin, dest, key):
        raise AssertionError("快取命中時不應呼叫 Google API")

    monkeypatch.setattr(rent_cog, "scrape_591", fake_scrape)
    monkeypatch.setattr(rent_cog, "get_commute_durations", boom_commute)
    monkeypatch.setattr(rent_cog.config, "GOOGLE_API_KEY", "KEY")

    await rent_cog.RentCog(bot).run_check()

    assert len(channel.sent) == 1
    assert repo.is_seen("3") is True


@pytest.mark.asyncio
async def test_regression_run_check_retries_when_channel_unavailable(tmp_path, monkeypatch):
    from cogs import rent_cog

    repo = JsonRepository(str(tmp_path / "data.json"))
    repo.update_settings(search_urls=["https://list"], notify_channel_id=42)
    bot = NoChannelBot(repo)

    async def fake_scrape(url):
        return [Listing(id="7", url="https://rent.591.com.tw/7", title="套房")]

    monkeypatch.setattr(rent_cog, "scrape_591", fake_scrape)

    await rent_cog.RentCog(bot).run_check()
    assert repo.is_seen("7") is False
