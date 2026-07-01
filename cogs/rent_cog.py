from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from models import CommuteDurations
from services.commute import get_commute_durations
from services.filtering import should_notify
from services.notifier import send_listing
from services.scraper import scrape_591

logger = logging.getLogger(__name__)

_STATUS_EMBED_COLOR = 0x3498DB  # 藍色：狀態總覽


class RentCog(commands.Cog):
    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def repo(self):
        return self.bot.repo

    # ---------- 背景流程 ----------
    async def run_check(self) -> None:
        settings = self.repo.get_settings()
        if not settings.search_urls or settings.notify_channel_id is None:
            logger.info("[Bot] 未設定搜尋網址或通知頻道，略過本次")
            return

        merged: dict[str, object] = {}
        for url in settings.search_urls:
            for listing in await scrape_591(url):
                merged.setdefault(listing.id, listing)
        listings = [x for x in merged.values() if not self.repo.is_seen(x.id)]
        logger.info("[Bot] 新物件數量：%d", len(listings))
        if not listings:
            return

        channel = self.bot.get_channel(settings.notify_channel_id)
        if channel is None:
            logger.warning("[Bot] 找不到通知頻道 %s，本次不處理（保留待下次重試）", settings.notify_channel_id)
            return
        commute_on = bool(settings.work_address and config.GOOGLE_API_KEY)

        for listing in listings:
            durations: CommuteDurations | None = None
            if commute_on:
                cached = self.repo.get_commute(listing.address)
                if cached is not None:
                    durations = cached
                else:
                    durations = await get_commute_durations(
                        listing.address, settings.work_address, config.GOOGLE_API_KEY
                    )
                    self.repo.set_commute(listing.address, durations)

            if not should_notify(durations, settings.max_minutes):
                logger.info("[Bot] 略過 %s：所有設定上限的通勤皆超時", listing.id)
                self.repo.add_seen(listing.id)
                continue

            await send_listing(channel, listing, durations)
            self.repo.add_seen(listing.id)

    # ---------- 排程 ----------
    @tasks.loop(minutes=config.DEFAULT_INTERVAL_MINUTES)
    async def scheduler(self) -> None:
        await self.run_check()

    async def cog_load(self) -> None:
        interval = self.repo.get_settings().interval_minutes
        self.scheduler.change_interval(minutes=interval)
        self.scheduler.start()

    # ---------- slash 指令 ----------
    @app_commands.command(name="設定通知頻道", description="把目前頻道設為新物件通知頻道")
    async def set_notify_channel(self, interaction: discord.Interaction):
        self.repo.update_settings(notify_channel_id=interaction.channel_id)
        await interaction.response.send_message("已設定為通知頻道。", ephemeral=True)

    @app_commands.command(name="設定收藏頻道", description="把目前頻道設為收藏頻道")
    async def set_favorite_channel(self, interaction: discord.Interaction):
        self.repo.update_settings(favorite_channel_id=interaction.channel_id)
        await interaction.response.send_message("已設定為收藏頻道。", ephemeral=True)

    @app_commands.command(name="新增搜尋網址", description="新增一個 591 搜尋網址")
    @app_commands.describe(url="591 搜尋結果頁網址")
    async def add_url(self, interaction: discord.Interaction, url: str):
        urls = self.repo.get_settings().search_urls
        if url not in urls:
            urls.append(url)
            self.repo.update_settings(search_urls=urls)
        await interaction.response.send_message(f"已新增：{url}", ephemeral=True)

    @app_commands.command(name="移除搜尋網址", description="移除一個 591 搜尋網址")
    @app_commands.describe(url="要移除的網址")
    async def remove_url(self, interaction: discord.Interaction, url: str):
        urls = [u for u in self.repo.get_settings().search_urls if u != url]
        self.repo.update_settings(search_urls=urls)
        await interaction.response.send_message(f"已移除：{url}", ephemeral=True)

    @app_commands.command(name="列出搜尋網址", description="列出目前所有搜尋網址")
    async def list_urls(self, interaction: discord.Interaction):
        urls = self.repo.get_settings().search_urls
        body = "\n".join(f"• {u}" for u in urls) or "（尚無）"
        await interaction.response.send_message(body, ephemeral=True)

    @app_commands.command(name="設定通勤上限", description="設定某交通模式的通勤分鐘上限（0=不限）")
    @app_commands.describe(模式="walking / transit / bicycling", 分鐘="上限分鐘，0 代表不限")
    @app_commands.choices(模式=[
        app_commands.Choice(name="walking", value="walking"),
        app_commands.Choice(name="transit", value="transit"),
        app_commands.Choice(name="bicycling", value="bicycling"),
    ])
    async def set_limit(self, interaction: discord.Interaction,
                        模式: app_commands.Choice[str], 分鐘: int):
        max_minutes = dict(self.repo.get_settings().max_minutes)
        max_minutes[模式.value] = None if 分鐘 <= 0 else 分鐘
        self.repo.update_settings(max_minutes=max_minutes)
        await interaction.response.send_message(
            f"已設定 {模式.value} 上限為 {'不限' if 分鐘 <= 0 else f'{分鐘} 分鐘'}。", ephemeral=True
        )

    @app_commands.command(name="設定工作地址", description="設定通勤計算的目的地")
    @app_commands.describe(地址="工作地址")
    async def set_work_address(self, interaction: discord.Interaction, 地址: str):
        self.repo.update_settings(work_address=地址)
        await interaction.response.send_message(f"已設定工作地址：{地址}", ephemeral=True)

    @app_commands.command(name="設定排程間隔", description="調整背景檢查間隔（分鐘）")
    @app_commands.describe(分鐘="間隔分鐘數")
    async def set_interval(self, interaction: discord.Interaction, 分鐘: int):
        分鐘 = max(1, 分鐘)
        self.repo.update_settings(interval_minutes=分鐘)
        self.scheduler.change_interval(minutes=分鐘)
        if not self.scheduler.is_running():
            self.scheduler.start()
        await interaction.response.send_message(f"已設定間隔為 {分鐘} 分鐘。", ephemeral=True)

    @app_commands.command(name="狀態", description="顯示目前所有設定")
    async def status(self, interaction: discord.Interaction):
        s = self.repo.get_settings()
        embed = discord.Embed(title="📋 目前設定", color=_STATUS_EMBED_COLOR)
        embed.add_field(name="搜尋網址數", value=str(len(s.search_urls)), inline=True)
        embed.add_field(name="間隔", value=f"{s.interval_minutes} 分鐘", inline=True)
        embed.add_field(name="工作地址", value=s.work_address or "（未設）", inline=False)
        embed.add_field(name="通勤上限", value=str(s.max_minutes), inline=False)
        embed.add_field(name="通知頻道", value=str(s.notify_channel_id or "（未設）"), inline=True)
        embed.add_field(name="收藏頻道", value=str(s.favorite_channel_id or "（未設）"), inline=True)
        embed.add_field(name="預約頻道", value=str(s.visit_channel_id or "（未設）"), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="立即檢查", description="手動觸發一次爬取流程")
    async def check_now(self, interaction: discord.Interaction):
        await interaction.response.send_message("開始檢查…", ephemeral=True)
        await self.run_check()

    @app_commands.command(name="啟動排程", description="啟動背景檢查迴圈")
    async def start_loop(self, interaction: discord.Interaction):
        if not self.scheduler.is_running():
            self.scheduler.start()
        await interaction.response.send_message("排程已啟動。", ephemeral=True)

    @app_commands.command(name="停止排程", description="停止背景檢查迴圈")
    async def stop_loop(self, interaction: discord.Interaction):
        self.scheduler.cancel()
        await interaction.response.send_message("排程已停止。", ephemeral=True)


async def setup(bot) -> None:
    await bot.add_cog(RentCog(bot))
