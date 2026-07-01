from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from models import BookedVisit
from views.listing_view import BookButton, BookVisitView


def _make_listing_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🏠 591 新物件：套房",
        description="🔗 https://rent.591.com.tw/123",
    )
    embed.add_field(name="💰 租金", value="1.2萬", inline=True)
    embed.add_field(name="📍 地址", value="中正區-忠孝東路", inline=False)
    return embed


@pytest.mark.asyncio
async def test_book_button_opens_view_with_selects():
    button = BookButton("123")
    interaction = MagicMock()
    interaction.message.embeds = [_make_listing_embed()]
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    view = interaction.response.send_message.call_args.kwargs["view"]
    assert isinstance(view, BookVisitView)
    assert view.url == "https://rent.591.com.tw/123"
    assert view.address == "中正區-忠孝東路"


@pytest.mark.asyncio
async def test_book_button_without_embed_replies_error():
    button = BookButton("123")
    interaction = MagicMock()
    interaction.message.embeds = []
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    assert "無法讀取物件資訊" in interaction.response.send_message.call_args.args[0]


def _confirm_interaction(visit_channel_id, channel=None, existing=None):
    interaction = MagicMock()
    interaction.user.mention = "@me"
    interaction.response.send_message = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    repo = interaction.client.repo
    repo.get_booked.return_value = existing or []
    repo.add_booked = MagicMock()
    repo.get_settings.return_value = MagicMock(visit_channel_id=visit_channel_id)
    interaction.client.get_channel.return_value = channel
    return interaction


def _view_with_selection():
    view = BookVisitView("123", "https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路")
    view.selected_date = "2026-06-28"
    view.selected_time = "15:00"
    return view


@pytest.mark.asyncio
async def test_confirm_persists_and_posts_embed_to_channel():
    channel = MagicMock()
    channel.send = AsyncMock()
    interaction = _confirm_interaction(visit_channel_id=246810, channel=channel)
    view = _view_with_selection()

    await view.confirm(interaction)

    interaction.client.repo.add_booked.assert_called_once()
    saved = interaction.client.repo.add_booked.call_args.args[0]
    assert isinstance(saved, BookedVisit)
    assert saved.visit_time == "2026-06-28 (日) 15:00"
    channel.send.assert_awaited_once()
    posted_embed = channel.send.call_args.kwargs["embed"]
    assert any(f.value == "2026-06-28 (日) 15:00" for f in posted_embed.fields)
    interaction.response.edit_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirm_without_channel_falls_back_to_ephemeral():
    interaction = _confirm_interaction(visit_channel_id=None)
    view = _view_with_selection()

    await view.confirm(interaction)

    interaction.client.repo.add_booked.assert_called_once()
    interaction.response.send_message.assert_awaited_once()
    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True
    assert interaction.response.send_message.call_args.kwargs.get("embed") is not None
    assert "尚未設定預約頻道" in interaction.response.send_message.call_args.kwargs["content"]
    interaction.client.get_channel.assert_not_called()


@pytest.mark.asyncio
async def test_confirm_channel_send_failure_falls_back_to_ephemeral():
    channel = MagicMock()
    channel.send = AsyncMock(side_effect=discord.HTTPException(MagicMock(), "boom"))
    interaction = _confirm_interaction(visit_channel_id=246810, channel=channel)
    view = _view_with_selection()

    await view.confirm(interaction)

    interaction.client.repo.add_booked.assert_called_once()
    interaction.response.send_message.assert_awaited_once()
    content = interaction.response.send_message.call_args.kwargs["content"]
    assert "預約頻道發送失敗" in content
    assert "尚未設定預約頻道" not in content
    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True
    assert interaction.response.send_message.call_args.kwargs.get("embed") is not None


@pytest.mark.asyncio
async def test_confirm_reschedule_notes_old_and_new_time():
    existing = [BookedVisit(
        listing_id="123",
        url="https://rent.591.com.tw/123",
        address="中正區-忠孝東路",
        price="1.2萬",
        visit_time="2026-06-25 (四) 10:00",
    )]
    channel = MagicMock()
    channel.send = AsyncMock()
    interaction = _confirm_interaction(visit_channel_id=246810, channel=channel, existing=existing)
    view = _view_with_selection()

    await view.confirm(interaction)

    note = channel.send.call_args.kwargs["content"]
    assert "已更新" in note
    assert "2026-06-25 (四) 10:00" in note
    assert "2026-06-28 (日) 15:00" in note


@pytest.mark.asyncio
async def test_confirm_without_selection_prompts_and_does_not_persist():
    interaction = _confirm_interaction(visit_channel_id=246810, channel=MagicMock())
    view = BookVisitView("123", "https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路")

    await view.confirm(interaction)

    assert "請先選好" in interaction.response.send_message.call_args.args[0]
    interaction.client.repo.add_booked.assert_not_called()
