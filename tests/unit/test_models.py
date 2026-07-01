from models import Listing, CommuteDurations, Settings


def test_listing_from_dict_fills_defaults_for_missing_fields():
    raw = {"id": "123", "url": "https://rent.591.com.tw/123"}
    listing = Listing.from_dict(raw)
    assert listing.id == "123"
    assert listing.title == "(無標題)"
    assert listing.price == "(無租金)"
    assert listing.address == "(無地址)"
    assert listing.size == "(未標示)"
    assert listing.url == "https://rent.591.com.tw/123"
    assert listing.image is None


def test_listing_from_dict_keeps_image_url_when_present():
    raw = {
        "id": "123",
        "url": "https://rent.591.com.tw/123",
        "image": "https://img2.591.com.tw/house/x.jpg!510x400.jpg",
    }
    listing = Listing.from_dict(raw)
    assert listing.image == "https://img2.591.com.tw/house/x.jpg!510x400.jpg"


def test_listing_from_dict_treats_empty_image_as_none():
    raw = {"id": "123", "url": "https://rent.591.com.tw/123", "image": ""}
    assert Listing.from_dict(raw).image is None


def test_commute_durations_round_trips_through_dict():
    d = CommuteDurations(walking="5 分鐘", transit=None, bicycling="3 分鐘")
    assert d.to_dict() == {"walking": "5 分鐘", "transit": None, "bicycling": "3 分鐘"}
    assert CommuteDurations.from_dict(d.to_dict()) == d


def test_settings_defaults_are_empty_and_unset():
    s = Settings.default()
    assert s.search_urls == []
    assert s.work_address is None
    assert s.max_minutes == {"walking": None, "transit": None, "bicycling": None}
    assert s.interval_minutes == 30
    assert s.notify_channel_id is None
    assert s.favorite_channel_id is None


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
