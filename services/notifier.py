from __future__ import annotations

import logging

import discord

from models import CommuteDurations, Listing
from views.listing_view import build_listing_view

logger = logging.getLogger(__name__)

_LISTING_EMBED_COLOR = 0x2ECC71  # 綠色：新物件通知


def _fmt(value: str | None) -> str:
    return f"約 {value}" if value else "無法取得"


def build_listing_embed(listing: Listing, durations: CommuteDurations | None) -> discord.Embed:
    embed = discord.Embed(
        title=f"🏠 591 新物件：{listing.title}",
        description=f"🔗 {listing.url}",
        color=_LISTING_EMBED_COLOR,
    )
    embed.add_field(name="💰 租金", value=listing.price, inline=True)
    embed.add_field(name="📐 坪數", value=listing.size, inline=True)
    embed.add_field(name="📍 地址", value=listing.address, inline=False)
    embed.add_field(name="🚶 步行", value=_fmt(durations.walking if durations else None), inline=True)
    embed.add_field(name="🚇 大眾運輸", value=_fmt(durations.transit if durations else None), inline=True)
    embed.add_field(name="🚲 自行車", value=_fmt(durations.bicycling if durations else None), inline=True)
    if listing.image:
        embed.set_image(url=listing.image)
    return embed


async def send_listing(
    channel: discord.abc.Messageable, listing: Listing, durations: CommuteDurations | None
) -> None:
    """發送單一物件通知（含收藏按鈕）。發送失敗只記錄、不中斷。"""
    try:
        await channel.send(embed=build_listing_embed(listing, durations),
                           view=build_listing_view(listing.id))
    except discord.DiscordException:
        logger.exception("[Notifier] 發送物件 %s 失敗", listing.id)
