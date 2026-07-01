import pytest

import config


def test_constants_are_named():
    assert config.DEFAULT_INTERVAL_MINUTES == 30
    assert config.COMMUTE_MODES == ("walking", "transit", "bicycling")
    assert config.FAVORITE_CUSTOM_ID_PREFIX == "fav"


def test_require_token_raises_when_missing(monkeypatch):
    monkeypatch.setattr(config, "DISCORD_TOKEN", None)
    with pytest.raises(RuntimeError, match="DISCORD_TOKEN"):
        config.require_token()


def test_require_token_returns_value_when_set(monkeypatch):
    monkeypatch.setattr(config, "DISCORD_TOKEN", "abc")
    assert config.require_token() == "abc"


def test_book_visit_constants_present():
    import config
    assert config.BOOK_CUSTOM_ID_PREFIX == "book"
    assert config.VISIT_DATE_RANGE_DAYS == 14
    assert config.VISIT_TIME_START_HOUR == 10
    assert config.VISIT_TIME_END_HOUR == 22
