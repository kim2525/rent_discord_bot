from unittest.mock import AsyncMock, MagicMock

import pytest

from cogs.viewing_cog import ViewingCog


@pytest.mark.asyncio
async def test_set_visit_time_writes_setting_and_replies():
    bot = MagicMock()
    bot.repo = MagicMock()
    cog = ViewingCog(bot)
    interaction = MagicMock()
    interaction.response.send_message = AsyncMock()

    # app_commands.Command 包裝後，實際邏輯在 .callback
    await cog.set_visit_time.callback(cog, interaction, "本週六下午")

    bot.repo.update_settings.assert_called_once_with(default_visit_time="本週六下午")
    interaction.response.send_message.assert_awaited_once()
    sent = interaction.response.send_message.call_args.args[0]
    assert "本週六下午" in sent


@pytest.mark.asyncio
async def test_set_visit_channel_writes_current_channel_and_replies():
    bot = MagicMock()
    bot.repo = MagicMock()
    cog = ViewingCog(bot)
    interaction = MagicMock()
    interaction.channel_id = 246810
    interaction.response.send_message = AsyncMock()

    await cog.set_visit_channel.callback(cog, interaction)

    bot.repo.update_settings.assert_called_once_with(visit_channel_id=246810)
    interaction.response.send_message.assert_awaited_once()
