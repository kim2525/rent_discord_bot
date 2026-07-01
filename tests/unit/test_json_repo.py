import json

import pytest

from models import BookedVisit, CommuteDurations
from repository.json_repo import JsonRepository


def _repo(tmp_path):
    return JsonRepository(str(tmp_path / "data.json"))


def _booked(listing_id="123", visit_time="2026-06-28 (日) 15:00"):
    return BookedVisit(
        listing_id=listing_id,
        url=f"https://rent.591.com.tw/{listing_id}",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time=visit_time,
    )


def test_missing_file_yields_default_settings_and_empty_state(tmp_path):
    repo = _repo(tmp_path)
    settings = repo.get_settings()
    assert settings.search_urls == []
    assert settings.interval_minutes == 30
    assert repo.is_seen("1") is False
    assert repo.is_favorited("1") is False
    assert repo.get_commute("某地址") is None


def test_update_settings_persists_to_disk(tmp_path):
    path = tmp_path / "data.json"
    repo = JsonRepository(str(path))
    repo.update_settings(notify_channel_id=999, search_urls=["https://x"])
    reloaded = JsonRepository(str(path))
    s = reloaded.get_settings()
    assert s.notify_channel_id == 999
    assert s.search_urls == ["https://x"]


def test_add_seen_and_is_seen(tmp_path):
    repo = _repo(tmp_path)
    repo.add_seen("123")
    assert repo.is_seen("123") is True
    assert repo.is_seen("456") is False


def test_commute_cache_round_trip(tmp_path):
    repo = _repo(tmp_path)
    d = CommuteDurations(walking="5 分鐘", transit=None, bicycling="3 分鐘")
    repo.set_commute("台北市信義區", d)
    got = repo.get_commute("台北市信義區")
    assert got == d


def test_add_favorited_and_is_favorited(tmp_path):
    repo = _repo(tmp_path)
    repo.add_favorited("789")
    assert repo.is_favorited("789") is True


def test_corrupt_file_falls_back_to_empty_state(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{ not valid json", encoding="utf-8")
    repo = JsonRepository(str(path))
    assert repo.get_settings().search_urls == []


def test_regression_legacy_array_format_is_tolerated_as_seen_ids(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(json.dumps(["111", "222"]), encoding="utf-8")
    repo = JsonRepository(str(path))
    assert repo.is_seen("111") is True
    assert repo.get_settings().search_urls == []


def test_regression_legacy_string_commute_value_is_ignored(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(
        json.dumps({"commute_cache": {"台北市": "15 分鐘"}}), encoding="utf-8"
    )
    repo = JsonRepository(str(path))
    assert repo.get_commute("台北市") is None


def test_update_settings_rejects_unknown_field(tmp_path):
    repo = _repo(tmp_path)
    with pytest.raises(KeyError, match="notify_channel"):
        repo.update_settings(notify_channel=123)  # 正確欄位名為 notify_channel_id
    # 拒絕後不應污染既有設定
    assert repo.get_settings().notify_channel_id is None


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


def test_visit_channel_id_defaults_to_none(tmp_path):
    assert _repo(tmp_path).get_settings().visit_channel_id is None


def test_update_and_read_back_visit_channel_id(tmp_path):
    repo = _repo(tmp_path)
    repo.update_settings(visit_channel_id=987654321)
    assert repo.get_settings().visit_channel_id == 987654321


def test_visit_channel_id_persists_across_reload(tmp_path):
    path = str(tmp_path / "data.json")
    JsonRepository(path).update_settings(visit_channel_id=55667788)
    assert JsonRepository(path).get_settings().visit_channel_id == 55667788


def test_add_booked_and_is_booked(tmp_path):
    repo = _repo(tmp_path)
    assert repo.is_booked("123") is False
    repo.add_booked(_booked())
    assert repo.is_booked("123") is True


def test_get_booked_round_trips_across_reload(tmp_path):
    path = str(tmp_path / "data.json")
    JsonRepository(path).add_booked(_booked())
    booked = JsonRepository(path).get_booked()
    assert len(booked) == 1
    assert booked[0].listing_id == "123"
    assert booked[0].visit_time == "2026-06-28 (日) 15:00"


def test_add_booked_upserts_same_listing_as_reschedule(tmp_path):
    repo = _repo(tmp_path)
    repo.add_booked(_booked(visit_time="2026-06-25 (四) 10:00"))
    repo.add_booked(_booked(visit_time="2026-06-28 (日) 15:00"))
    booked = repo.get_booked()
    assert len(booked) == 1               # 仍只有一筆（改期、非新增）
    assert booked[0].visit_time == "2026-06-28 (日) 15:00"


def test_missing_booked_visits_field_is_tolerated(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"seen_ids": ["1"]}), encoding="utf-8")
    repo = JsonRepository(str(path))
    assert repo.get_booked() == []
    assert repo.is_booked("1") is False
