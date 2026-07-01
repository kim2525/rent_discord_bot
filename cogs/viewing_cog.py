from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

logger = logging.getLogger(__name__)


class ViewingCog(commands.Cog):
    """預約看房相關設定指令。"""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def repo(self):
        return self.bot.repo

    @app_commands.command(name="設定方便時間", description="設定預約看房模板的預設方便時間")
    @app_commands.describe(時間="例：本週六下午、平日晚上 7 點後")
    async def set_visit_time(self, interaction: discord.Interaction, 時間: str):
        self.repo.update_settings(default_visit_time=時間)
        await interaction.response.send_message(
            f"已設定預設方便時間：{時間}", ephemeral=True
        )

    @app_commands.command(name="設定預約頻道", description="把目前頻道設為預約看房連結的通知頻道")
    async def set_visit_channel(self, interaction: discord.Interaction):
        self.repo.update_settings(visit_channel_id=interaction.channel_id)
        await interaction.response.send_message("已設定為預約看房頻道。", ephemeral=True)


async def setup(bot) -> None:
    await bot.add_cog(ViewingCog(bot))
