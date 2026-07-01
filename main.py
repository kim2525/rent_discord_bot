from __future__ import annotations

import logging

import discord
from discord.ext import commands

import config
from repository.base import BotRepository
from repository.json_repo import JsonRepository
from views.listing_view import BookButton, FavoriteButton, VisitButton

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RentBot(commands.Bot):
    """承載持久化層的 Bot；以具型別屬性宣告 repo，避免動態屬性洩漏抽象。"""

    repo: BotRepository


def create_bot(data_path: str = config.DATA_FILE) -> RentBot:
    intents = discord.Intents.default()  # guilds 預設開啟，無需 message_content
    bot = RentBot(command_prefix="!", intents=intents)
    bot.repo = JsonRepository(data_path)

    @bot.event
    async def setup_hook() -> None:
        bot.add_dynamic_items(FavoriteButton)      # 註冊持久化收藏按鈕
        bot.add_dynamic_items(VisitButton)         # 註冊持久化預約看房按鈕
        bot.add_dynamic_items(BookButton)          # 註冊持久化已約看房按鈕
        await bot.load_extension("cogs.rent_cog")
        await bot.load_extension("cogs.viewing_cog")
        await bot.tree.sync()
        logger.info("[Bot] setup_hook 完成，指令已同步")

    @bot.event
    async def on_ready() -> None:
        logger.info("[Bot] 已登入為 %s", bot.user)

    return bot


def main() -> None:
    bot = create_bot()
    bot.run(config.require_token())


if __name__ == "__main__":
    main()
