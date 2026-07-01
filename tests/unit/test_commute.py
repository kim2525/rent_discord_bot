import json

import pytest

from models import CommuteDurations
from services import commute


def _ok_response(text):
    return {"rows": [{"elements": [{"status": "OK", "duration": {"text": text}}]}]}


@pytest.mark.asyncio
async def test_returns_duration_text_per_mode(monkeypatch):
    def fake_fetch(origin, destination, mode, api_key):
        return {"walking": "20 分鐘", "transit": "15 分鐘", "bicycling": "8 分鐘"}[mode]

    monkeypatch.setattr(commute, "_fetch_one", fake_fetch)
    result = await commute.get_commute_durations("A", "B", "KEY")
    assert result == CommuteDurations(walking="20 分鐘", transit="15 分鐘", bicycling="8 分鐘")


@pytest.mark.asyncio
async def test_mode_failure_yields_none_for_that_mode_only(monkeypatch):
    def fake_fetch(origin, destination, mode, api_key):
        if mode == "transit":
            return None
        return "10 分鐘"

    monkeypatch.setattr(commute, "_fetch_one", fake_fetch)
    result = await commute.get_commute_durations("A", "B", "KEY")
    assert result == CommuteDurations(walking="10 分鐘", transit=None, bicycling="10 分鐘")


def test_fetch_one_parses_ok_element(monkeypatch):
    payload = json.dumps(_ok_response("12 分鐘")).encode("utf-8")

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return payload

    monkeypatch.setattr(commute.urllib.request, "urlopen", lambda req, timeout=0: FakeResp())
    assert commute._fetch_one("A", "B", "walking", "KEY") == "12 分鐘"


def test_fetch_one_returns_none_on_non_ok_status(monkeypatch):
    payload = json.dumps(
        {"rows": [{"elements": [{"status": "ZERO_RESULTS"}]}]}
    ).encode("utf-8")

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return payload

    monkeypatch.setattr(commute.urllib.request, "urlopen", lambda req, timeout=0: FakeResp())
    assert commute._fetch_one("A", "B", "walking", "KEY") is None


def test_fetch_one_returns_none_on_exception(monkeypatch):
    def boom(req, timeout=0):
        raise OSError("network down")

    monkeypatch.setattr(commute.urllib.request, "urlopen", boom)
    assert commute._fetch_one("A", "B", "walking", "KEY") is None
