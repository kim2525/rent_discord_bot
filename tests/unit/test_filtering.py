from models import CommuteDurations
from services.filtering import parse_commute_minutes, should_notify


def test_parse_pure_minutes():
    assert parse_commute_minutes("15 分鐘") == 15


def test_parse_pure_hours():
    assert parse_commute_minutes("1 小時") == 60


def test_parse_hours_and_minutes():
    assert parse_commute_minutes("1 小時 5 分鐘") == 65
    assert parse_commute_minutes("2 小時 30 分鐘") == 150


def test_parse_none_and_empty_and_unknown_return_none():
    assert parse_commute_minutes(None) is None
    assert parse_commute_minutes("") is None
    assert parse_commute_minutes("unknown") is None


def test_should_notify_true_when_durations_none():
    assert should_notify(None, {"walking": 10, "transit": None, "bicycling": None}) is True


def test_should_notify_true_when_no_limits_set():
    d = CommuteDurations(walking="60 分鐘", transit="40 分鐘", bicycling="20 分鐘")
    assert should_notify(d, {"walking": None, "transit": None, "bicycling": None}) is True


def test_should_notify_false_when_all_limited_modes_exceed():
    d = CommuteDurations(walking="20 分鐘", transit="40 分鐘", bicycling="5 分鐘")
    assert should_notify(d, {"walking": 10, "transit": 30, "bicycling": None}) is False


def test_should_notify_true_when_any_limited_mode_within_limit():
    d = CommuteDurations(walking="20 分鐘", transit="25 分鐘", bicycling=None)
    assert should_notify(d, {"walking": 10, "transit": 30, "bicycling": None}) is True


def test_should_notify_true_when_limited_mode_unparseable():
    d = CommuteDurations(walking=None, transit=None, bicycling=None)
    assert should_notify(d, {"walking": 10, "transit": 30, "bicycling": None}) is True
