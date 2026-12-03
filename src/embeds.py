from __future__ import annotations

import discord


class Colors:
    SUCCESS = 0x2ECC71
    ERROR = 0xE74C3C
    INFO = 0x3498DB
    WARNING = 0xF39C12
    MUSIC = 0xFF7700
    WELCOME = 0xF1C40F
    LEAVE = 0x2C3E50
    GPT = 0x74AA9C
    GEMINI = 0x4285F4


def _apply_metadata(
    embed: discord.Embed,
    *,
    actor: discord.abc.User | None = None,
    footer_prefix: str = "Actioned by",
    thumbnail_url: str | None = None,
) -> discord.Embed:
    if thumbnail_url:
        embed.set_thumbnail(url=thumbnail_url)
    if actor:
        embed.set_footer(text=f"{footer_prefix} {actor}", icon_url=actor.display_avatar.url)
    return embed


def success_embed(
    description: str,
    *,
    actor: discord.abc.User | None = None,
    footer_prefix: str = "Actioned by",
    thumbnail_url: str | None = None,
) -> discord.Embed:
    embed = discord.Embed(description=description, color=Colors.SUCCESS)
    return _apply_metadata(
        embed,
        actor=actor,
        footer_prefix=footer_prefix,
        thumbnail_url=thumbnail_url,
    )


def error_embed(description: str) -> discord.Embed:
    return discord.Embed(description=description, color=Colors.ERROR)


def info_embed(
    title: str,
    description: str = "",
    *,
    actor: discord.abc.User | None = None,
    footer_prefix: str = "Requested by",
    thumbnail_url: str | None = None,
) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=Colors.INFO)
    return _apply_metadata(
        embed,
        actor=actor,
        footer_prefix=footer_prefix,
        thumbnail_url=thumbnail_url,
    )


def warning_embed(
    title: str,
    description: str = "",
    *,
    actor: discord.abc.User | None = None,
    footer_prefix: str = "Requested by",
    thumbnail_url: str | None = None,
) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=Colors.WARNING)
    return _apply_metadata(
        embed,
        actor=actor,
        footer_prefix=footer_prefix,
        thumbnail_url=thumbnail_url,
    )