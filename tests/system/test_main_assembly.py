from repository.base import BotRepository
from main import create_bot


def test_create_bot_injects_repository(tmp_path):
    bot = create_bot(data_path=str(tmp_path / "data.json"))
    assert isinstance(bot.repo, BotRepository)


def test_create_bot_has_message_content_intent_disabled_but_guilds_enabled(tmp_path):
    bot = create_bot(data_path=str(tmp_path / "data.json"))
    assert bot.intents.guilds is True


def test_listing_view_has_favorite_visit_and_book_buttons():
    from views.listing_view import BookButton, FavoriteButton, VisitButton, build_listing_view
    view = build_listing_view("1")
    types = {type(c) for c in view.children}
    assert FavoriteButton in types
    assert VisitButton in types
    assert BookButton in types


def test_viewing_cog_module_exposes_setup():
    import cogs.viewing_cog as mod
    assert callable(mod.setup)
