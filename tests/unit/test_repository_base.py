import inspect

import pytest

from repository.base import BotRepository


def test_cannot_instantiate_abstract_repository():
    with pytest.raises(TypeError):
        BotRepository()


def test_declares_required_abstract_methods():
    expected = {
        "get_settings", "update_settings",
        "is_seen", "add_seen",
        "get_commute", "set_commute",
        "is_favorited", "add_favorited",
        "is_booked", "add_booked", "get_booked",
    }
    assert expected <= set(BotRepository.__abstractmethods__)
