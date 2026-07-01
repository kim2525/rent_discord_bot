from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

import views.listing_view as lv
from views.listing_view import VisitButton, VisitModal, _extract_listing_fields


def _make_listing_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🏠 591 新物件：套房",
        description="🔗 https://rent.591.com.tw/123",
    )
    embed.add_field(name="💰 租金", value="1.2萬", inline=True)
    embed.add_field(name="📍 地址", value="中正區-忠孝東路", inline=False)
    return embed


@pytest.mark.asyncio
async def test_button_opens_modal_with_default_time():
    button = VisitButton("123")
    interaction = MagicMock()
    interaction.message.embeds = [_make_listing_embed()]
    interaction.client.repo.get_settings.return_value = MagicMock(default_visit_time="本週六下午")
    interaction.response.send_modal = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_modal.assert_awaited_once()
    modal = interaction.response.send_modal.call_args.args[0]
    assert isinstance(modal, VisitModal)
    assert modal.url == "https://rent.591.com.tw/123"
    assert modal.address == "中正區-忠孝東路"
    assert modal.time_input.default == "本週六下午"


@pytest.mark.asyncio
async def test_button_without_embed_replies_error():
    button = VisitButton("123")
    interaction = MagicMock()
    interaction.message.embeds = []
    interaction.response.send_message = AsyncMock()

    await button.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    assert "無法讀取物件資訊" in interaction.response.send_message.call_args.args[0]


def _submit_interaction(visit_channel_id, channel=None):
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    interaction.delete_original_response = AsyncMock()
    interaction.client.repo.get_settings.return_value = MagicMock(visit_channel_id=visit_channel_id)
    interaction.client.get_channel.return_value = channel
    return interaction


@pytest.mark.asyncio
async def test_modal_submit_with_line_and_channel_posts_to_channel(monkeypatch):
    async def fake_scrape(url):
        return "@RENCO"
    monkeypatch.setattr(lv, "scrape_listing_line", fake_scrape)

    channel = MagicMock()
    channel.send = AsyncMock()
    interaction = _submit_interaction(visit_channel_id=246810, channel=channel)

    modal = VisitModal("https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路", "本週六下午")
    await modal.on_submit(interaction)

    interaction.client.get_channel.assert_called_once_with(246810)
    channel.send.assert_awaited_once()
    posted = channel.send.call_args.args[0]
    assert "https://line.me/R/ti/p/@RENCO" in posted
    assert "https://line.me/R/share?text=" in posted
    assert "中正區-忠孝東路" in posted and "本週六下午" in posted
    # 不額外確認：不對點擊者送臨時訊息，並清掉 defer 的暫存訊息
    interaction.followup.send.assert_not_awaited()
    interaction.delete_original_response.assert_awaited_once()


@pytest.mark.asyncio
async def test_modal_submit_with_line_but_no_channel_falls_back_to_ephemeral(monkeypatch):
    async def fake_scrape(url):
        return "shop99"
    monkeypatch.setattr(lv, "scrape_listing_line", fake_scrape)

    interaction = _submit_interaction(visit_channel_id=None)

    modal = VisitModal("https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路", "本週六下午")
    await modal.on_submit(interaction)

    content = interaction.followup.send.call_args.args[0]
    assert "https://line.me/R/ti/p/shop99" in content
    assert "https://line.me/R/share?text=" in content
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True
    interaction.client.get_channel.assert_not_called()


@pytest.mark.asyncio
async def test_modal_submit_without_line_sends_ephemeral_not_found(monkeypatch):
    async def fake_scrape(url):
        return None
    monkeypatch.setattr(lv, "scrape_listing_line", fake_scrape)

    # 即使已設定預約頻道，查無 LINE 仍只回臨時訊息、不送頻道
    interaction = _submit_interaction(visit_channel_id=246810, channel=MagicMock())

    modal = VisitModal("https://rent.591.com.tw/123", "1.2萬", "中正區-忠孝東路", None)
    await modal.on_submit(interaction)

    content = interaction.followup.send.call_args.args[0]
    assert "未提供 LINE" in content
    assert "line.me" not in content
    interaction.client.get_channel.assert_not_called()
