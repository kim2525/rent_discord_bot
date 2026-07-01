from models import CommuteDurations, Listing
from services.notifier import build_listing_embed


def _listing():
    return Listing(
        id="1", url="https://rent.591.com.tw/1", title="近捷運套房",
        price="1.3 萬", address="大安區-信義路", size="10 坪",
    )


def test_embed_includes_core_fields():
    embed = build_listing_embed(_listing(), CommuteDurations("5 分鐘", "12 分鐘", "8 分鐘"))
    text = embed.title + embed.description + "".join(
        f"{f.name}{f.value}" for f in embed.fields
    )
    assert "近捷運套房" in text
    assert "1.3 萬" in text
    assert "大安區-信義路" in text
    assert "10 坪" in text
    assert "https://rent.591.com.tw/1" in text


def test_embed_shows_commute_times_when_present():
    embed = build_listing_embed(_listing(), CommuteDurations("5 分鐘", "12 分鐘", "8 分鐘"))
    joined = "".join(f"{f.name}{f.value}" for f in embed.fields)
    assert "5 分鐘" in joined
    assert "12 分鐘" in joined
    assert "8 分鐘" in joined


def test_embed_shows_unavailable_when_durations_none():
    embed = build_listing_embed(_listing(), None)
    joined = "".join(f"{f.name}{f.value}" for f in embed.fields)
    assert "無法取得" in joined


def test_embed_sets_image_when_listing_has_image():
    listing = Listing(
        id="1", url="https://rent.591.com.tw/1", title="近捷運套房",
        price="1.3 萬", address="大安區-信義路", size="10 坪",
        image="https://img2.591.com.tw/house/x.jpg!510x400.jpg",
    )
    embed = build_listing_embed(listing, None)
    assert embed.image.url == "https://img2.591.com.tw/house/x.jpg!510x400.jpg"


def test_embed_has_no_image_when_listing_image_none():
    embed = build_listing_embed(_listing(), None)
    assert embed.image.url is None
