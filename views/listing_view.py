from __future__ import annotations

import datetime
import logging

import discord

import config
from config import BOOK_CUSTOM_ID_PREFIX, FAVORITE_CUSTOM_ID_PREFIX, VISIT_CUSTOM_ID_PREFIX
from models import BookedVisit
from services.line_link import build_visit_response
from services.scraper import scrape_listing_line
from services.visit_record import (
    build_booked_embed,
    build_date_options,
    build_time_options,
    format_visit_time,
)

logger = logging.getLogger(__name__)

_LISTING_URL_PREFIX = "🔗 "


def _extract_listing_fields(embed) -> tuple[str | None, str | None, str | None]:
    """從物件 embed 取出 (url, 租金, 地址)；取不到的回 None。"""
    url = None
    if embed.description and embed.description.startswith(_LISTING_URL_PREFIX):
        url = embed.description[len(_LISTING_URL_PREFIX):].strip()
    price = address = None
    for field in embed.fields:
        if "租金" in field.name:
            price = field.value
        elif "地址" in field.name:
            address = field.value
    return url, price, address


def _resolve_visit_channel(client):
    """取得已設定且可用的預約看房頻道；未設定或找不到時回 None。"""
    channel_id = client.repo.get_settings().visit_channel_id
    if channel_id is None:
        return None
    return client.get_channel(channel_id)


class FavoriteButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{FAVORITE_CUSTOM_ID_PREFIX}:(?P<id>\d+)",
):
    """「⭐ 收藏」按鈕：按下後把該物件轉發到收藏頻道。custom_id 內含 listing id。"""

    def __init__(self, listing_id: str) -> None:
        self.listing_id = listing_id
        super().__init__(
            discord.ui.Button(
                label="⭐ 收藏",
                style=discord.ButtonStyle.primary,
                custom_id=f"{FAVORITE_CUSTOM_ID_PREFIX}:{listing_id}",
            )
        )

    @property
    def custom_id(self) -> str:
        return self.item.custom_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["id"])

    async def callback(self, interaction: discord.Interaction) -> None:
        repo = interaction.client.repo
        settings = repo.get_settings()
        channel_id = settings.favorite_channel_id

        if channel_id is None:
            await interaction.response.send_message(
                "尚未設定收藏頻道，請先用 `/設定收藏頻道`。", ephemeral=True
            )
            return
        if repo.is_favorited(self.listing_id):
            await interaction.response.send_message("此物件已在收藏頻道。", ephemeral=True)
            return

        channel = interaction.client.get_channel(channel_id)
        if channel is None:
            await interaction.response.send_message(
                "找不到收藏頻道，請重新用 `/設定收藏頻道`。", ephemeral=True
            )
            return

        source_embed = interaction.message.embeds[0] if interaction.message.embeds else None
        content = f"⭐ {interaction.user.mention} 收藏了一個物件"
        await channel.send(content=content, embed=source_embed)
        repo.add_favorited(self.listing_id)
        await interaction.response.send_message("已轉發到收藏頻道。", ephemeral=True)


class VisitModal(discord.ui.Modal, title="預約看房"):
    """輸入方便時間後，抓房東 LINE 並回覆連結與模板。"""

    def __init__(self, url: str, price: str, address: str, default_time: str | None) -> None:
        super().__init__()
        self.url = url
        self.price = price
        self.address = address
        self.time_input = discord.ui.TextInput(
            label="方便時間",
            placeholder="例：本週六下午、平日晚上 7 點後",
            default=default_time or "",
            required=False,
            max_length=100,
        )
        self.add_item(self.time_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        line_id = await scrape_listing_line(self.url)
        content = build_visit_response(line_id, self.address, self.price, self.time_input.value)

        channel = _resolve_visit_channel(interaction.client) if line_id else None
        if channel is not None and await self._post_to_channel(channel, content, interaction):
            return
        # 查無 LINE、未設預約頻道、或頻道發送失敗：退回只給點擊者看的臨時訊息
        await interaction.followup.send(content, ephemeral=True)

    @staticmethod
    async def _post_to_channel(channel, content: str, interaction: discord.Interaction) -> bool:
        """把連結發到預約頻道；成功回 True 並清掉 defer 的暫存訊息（不額外確認）。失敗回 False 以便退回臨時訊息。"""
        try:
            await channel.send(content)
        except discord.DiscordException:
            logger.exception("[Visit] 發送預約看房頻道失敗，改以臨時訊息回覆")
            return False
        try:
            await interaction.delete_original_response()
        except discord.DiscordException:
            logger.debug("[Visit] 清除暫存回應失敗（可忽略）")
        return True


class VisitButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{VISIT_CUSTOM_ID_PREFIX}:(?P<id>\d+)",
):
    """「📅 預約看房」按鈕：彈出方便時間 Modal。custom_id 內含 listing id。"""

    def __init__(self, listing_id: str) -> None:
        self.listing_id = listing_id
        super().__init__(
            discord.ui.Button(
                label="📅 預約看房",
                style=discord.ButtonStyle.secondary,
                custom_id=f"{VISIT_CUSTOM_ID_PREFIX}:{listing_id}",
            )
        )

    @property
    def custom_id(self) -> str:
        return self.item.custom_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["id"])

    async def callback(self, interaction: discord.Interaction) -> None:
        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        url, price, address = _extract_listing_fields(embed) if embed else (None, None, None)
        if url is None:
            await interaction.response.send_message(
                "無法讀取物件資訊，請重試。", ephemeral=True
            )
            return
        default_time = interaction.client.repo.get_settings().default_visit_time
        await interaction.response.send_modal(
            VisitModal(url, price or "(無租金)", address or "(無地址)", default_time)
        )


class _DateSelect(discord.ui.Select):
    def __init__(self, options: list[tuple[str, str]]) -> None:
        super().__init__(
            placeholder="選擇看房日期",
            min_values=1,
            max_values=1,
            options=[discord.SelectOption(label=label, value=value) for value, label in options],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        self.view.selected_date = self.values[0]
        await interaction.response.defer()


class _TimeSelect(discord.ui.Select):
    def __init__(self, options: list[tuple[str, str]]) -> None:
        super().__init__(
            placeholder="選擇看房時間",
            min_values=1,
            max_values=1,
            options=[discord.SelectOption(label=label, value=value) for value, label in options],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        self.view.selected_time = self.values[0]
        await interaction.response.defer()


class _ConfirmBookButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(label="✅ 確認記錄", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.confirm(interaction)


class BookVisitView(discord.ui.View):
    """ephemeral 暫時 View：日期下拉 + 時間下拉 + 確認鈕；確認後持久化並貼預約頻道。"""

    def __init__(self, listing_id: str, url: str, price: str, address: str,
                 *, today: datetime.date | None = None) -> None:
        super().__init__(timeout=300)
        self.listing_id = listing_id
        self.url = url
        self.price = price
        self.address = address
        self.selected_date: str | None = None
        self.selected_time: str | None = None
        today = today or datetime.date.today()
        self.add_item(_DateSelect(build_date_options(today, config.VISIT_DATE_RANGE_DAYS)))
        self.add_item(_TimeSelect(build_time_options(config.VISIT_TIME_START_HOUR, config.VISIT_TIME_END_HOUR)))
        self.add_item(_ConfirmBookButton())

    async def confirm(self, interaction: discord.Interaction) -> None:
        if not (self.selected_date and self.selected_time):
            await interaction.response.send_message("請先選好日期與時間。", ephemeral=True)
            return

        repo = interaction.client.repo
        visit_time = format_visit_time(self.selected_date, self.selected_time)
        old_time = self._existing_visit_time(repo)
        booked_by = getattr(interaction.user, "mention", None) or getattr(
            interaction.user, "display_name", None
        )
        visit = BookedVisit(
            listing_id=self.listing_id,
            url=self.url,
            address=self.address,
            price=self.price,
            visit_time=visit_time,
            booked_by=booked_by,
            created_at=datetime.datetime.now().isoformat(timespec="seconds"),
        )
        repo.add_booked(visit)

        embed = build_booked_embed(visit)
        note = f"（已更新：原 {old_time} → 新 {visit_time}）" if old_time else None
        channel = _resolve_visit_channel(interaction.client)
        if channel is None:
            await self._reply_ephemeral(interaction, embed, note, no_channel=True)
        elif await self._post_to_channel(channel, embed, note, interaction):
            return
        else:
            await self._reply_ephemeral(interaction, embed, note, no_channel=False)

    def _existing_visit_time(self, repo) -> str | None:
        for v in repo.get_booked():
            if v.listing_id == self.listing_id:
                return v.visit_time
        return None

    @staticmethod
    async def _post_to_channel(channel, embed: discord.Embed, note: str | None,
                               interaction: discord.Interaction) -> bool:
        """貼行程卡到預約頻道；成功回 True 並把暫存 ephemeral 改為確認字樣。失敗回 False 以便退回臨時訊息。"""
        try:
            await channel.send(content=note, embed=embed)
        except discord.DiscordException:
            logger.exception("[Book] 發送預約看房頻道失敗，改以臨時訊息回覆")
            return False
        summary = "已更新看房時間。" if note else "已記錄看房時間。"
        try:
            await interaction.response.edit_message(content=summary, view=None)
        except discord.DiscordException:
            logger.debug("[Book] 更新暫存回應失敗（可忽略）")
        return True

    @staticmethod
    async def _reply_ephemeral(interaction: discord.Interaction, embed: discord.Embed,
                               note: str | None, *, no_channel: bool) -> None:
        if no_channel:
            content = note or "已記錄看房時間（尚未設定預約頻道，僅你看得到）。"
        else:
            content = note or "已記錄看房時間（預約頻道發送失敗，僅你看得到）。"
        await interaction.response.send_message(content=content, embed=embed, ephemeral=True)


class BookButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{BOOK_CUSTOM_ID_PREFIX}:(?P<id>\d+)",
):
    """「✅ 已約看房」按鈕：彈出日期/時間選單。custom_id 內含 listing id。"""

    def __init__(self, listing_id: str) -> None:
        self.listing_id = listing_id
        super().__init__(
            discord.ui.Button(
                label="✅ 已約看房",
                style=discord.ButtonStyle.success,
                custom_id=f"{BOOK_CUSTOM_ID_PREFIX}:{listing_id}",
            )
        )

    @property
    def custom_id(self) -> str:
        return self.item.custom_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["id"])

    async def callback(self, interaction: discord.Interaction) -> None:
        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        url, price, address = _extract_listing_fields(embed) if embed else (None, None, None)
        if url is None:
            await interaction.response.send_message(
                "無法讀取物件資訊，請重試。", ephemeral=True
            )
            return
        view = BookVisitView(self.listing_id, url, price or "(無租金)", address or "(無地址)")
        await interaction.response.send_message(
            "請選擇看房日期與時間：", view=view, ephemeral=True
        )


def build_listing_view(listing_id: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(FavoriteButton(listing_id))
    view.add_item(VisitButton(listing_id))
    view.add_item(BookButton(listing_id))
    return view
