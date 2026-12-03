from __future__ import annotations

import asyncio
import logging
import os
import random

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from google import genai
from openai import OpenAI

from embeds import Colors, error_embed

load_dotenv()

GPT_KEY = os.getenv("GPT_KEY")
GPT_ICON_URL = "https://cdn.discordapp.com/emojis/1095939132004454430.webp"
GEMINI_ICON_URL = "https://cdn.discordapp.com/emojis/1197557441210994698.webp"

VERIFICATION_LABELS = {
    discord.VerificationLevel.none: "None",
    discord.VerificationLevel.low: "Low",
    discord.VerificationLevel.medium: "Medium",
    discord.VerificationLevel.high: "High",
    discord.VerificationLevel.highest: "Highest",
}

CONTENT_FILTER_LABELS = {
    discord.ContentFilter.disabled: "Disabled",
    discord.ContentFilter.no_role: "No Role",
    discord.ContentFilter.all_members: "All Members",
}

NSFW_LABELS = {
    discord.NSFWLevel.default: "Default",
    discord.NSFWLevel.explicit: "Explicit",
    discord.NSFWLevel.safe: "Safe",
    discord.NSFWLevel.age_restricted: "Age Restricted",
}

MFA_LABELS = {
    discord.MFALevel.disabled: "Not Required",
    discord.MFALevel.require_2fa: "Required",
}

INVITE_DURATION_CHOICES = [
    app_commands.Choice(name="30 minutes", value=1800),
    app_commands.Choice(name="1 hour", value=3600),
    app_commands.Choice(name="6 hours", value=21600),
    app_commands.Choice(name="12 hours", value=43200),
    app_commands.Choice(name="1 day", value=86400),
    app_commands.Choice(name="7 days", value=604800),
    app_commands.Choice(name="Never", value=0),
]

INVITABLE_CHANNELS = (
    discord.TextChannel,
    discord.VoiceChannel,
    discord.ForumChannel,
    discord.StageChannel,
)


def _truncate(text: str, limit: int) -> str:
    return f"{text[:limit - 3]}..." if len(text) > limit else text


def _build_boost_bar(boost_count: int, max_slots: int = 14) -> str:
    filled = min(boost_count, max_slots)
    return ("█" * filled) + ("░" * (max_slots - filled))


class User(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._openai_client = OpenAI(api_key=GPT_KEY) if GPT_KEY else None
        self._gemini_client: genai.Client | None = None

    def _get_gemini_client(self) -> genai.Client:
        if self._gemini_client is None:
            self._gemini_client = genai.Client()
        return self._gemini_client

    @app_commands.command(name="roll", description="Roll a random whole number between a selected range")
    async def roll_int(self, interaction: discord.Interaction, x: int, y: int) -> None:
        if x > y:
            await interaction.response.send_message(
                embed=error_embed("The minimum value cannot be greater than the maximum value."),
                ephemeral=True,
            )
            return

        rolled = random.randint(x, y)
        embed = discord.Embed(description=f"Your roll: **{rolled}**", color=Colors.INFO)
        embed.add_field(name="Range", value=f"`{x}` — `{y}`", inline=True)
        embed.set_footer(text=f"Rolled by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="roll_f", description="Roll a random float number between 0 and 1")
    async def roll_f(self, interaction: discord.Interaction) -> None:
        rolled = random.random()
        embed = discord.Embed(description=f"Your roll: **{rolled:.6f}**", color=Colors.INFO)
        embed.add_field(name="Range", value="`0.0` — `1.0`", inline=True)
        embed.set_footer(text=f"Rolled by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="avatar", description="Display a user's avatar")
    @app_commands.describe(user="The user to get the avatar of (defaults to you)")
    async def avatar(self, interaction: discord.Interaction, user: discord.User | None = None) -> None:
        target = user or interaction.user
        embed = discord.Embed(title=f"{target.name}'s Avatar", color=Colors.INFO)
        embed.set_image(url=target.display_avatar.url)
        embed.add_field(name="Avatar URL", value=f"[Click here]({target.display_avatar.url})", inline=False)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="roles", description="Display a user's roles")
    @app_commands.guild_only()
    @app_commands.describe(user="The user to get roles of (defaults to you)")
    async def roles(self, interaction: discord.Interaction, user: discord.User | None = None) -> None:
        member = interaction.user if user is None else interaction.guild.get_member(user.id)
        if member is None:
            await interaction.response.send_message(
                embed=error_embed(f"User {user.mention} is not a member of this server."),
                ephemeral=True,
            )
            return

        role_mentions = [role.mention for role in member.roles if role.name != "@everyone"]
        roles_display = ", ".join(role_mentions) if role_mentions else "No roles"

        embed = discord.Embed(
            title=f"{member.display_name}'s Roles",
            description=roles_display,
            color=Colors.INFO,
        )
        embed.add_field(name="Total Roles", value=str(len(role_mentions)), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="gpt", description="Ask ChatGPT")
    async def gpt(self, interaction: discord.Interaction, prompt: str) -> None:
        if self._openai_client is None:
            await interaction.response.send_message(
                embed=error_embed("ChatGPT is not configured."),
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True)

        def query() -> str:
            resp = self._openai_client.responses.create(
                model="gpt-5-mini",
                input=prompt,
                store=True,
            )
            return (resp.output_text or "").strip()

        try:
            reply = await asyncio.to_thread(query)
        except Exception as exc:
            logging.exception("OpenAI request failed", exc_info=exc)
            await interaction.followup.send(embed=error_embed("Failed to get a response from ChatGPT."))
            return

        embed = discord.Embed(description=_truncate(reply or "No response returned.", 4096), color=Colors.GPT)
        embed.set_author(name="ChatGPT", icon_url=GPT_ICON_URL)
        embed.set_footer(text=f"Q: {_truncate(prompt, 100)}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="gemini", description="Ask Gemini")
    async def gemini(self, interaction: discord.Interaction, prompt: str) -> None:
        await interaction.response.defer(thinking=True)

        def query() -> str:
            client = self._get_gemini_client()
            resp = client.models.generate_content(model="gemini-3-flash-preview", contents=prompt)
            return (resp.text or "").strip()

        try:
            reply = await asyncio.to_thread(query)
        except Exception as exc:
            logging.exception("Gemini request failed", exc_info=exc)
            await interaction.followup.send(embed=error_embed("Failed to get a response from Gemini."))
            return

        embed = discord.Embed(description=_truncate(reply or "No response returned.", 4096), color=Colors.GEMINI)
        embed.set_author(name="Gemini", icon_url=GEMINI_ICON_URL)
        embed.set_footer(text=f"Q: {_truncate(prompt, 100)}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="serverinfo", description="Display detailed information about this server")
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        guild = interaction.guild

        bots = sum(1 for member in guild.members if member.bot)
        humans = len(guild.members) - bots
        online = sum(1 for member in guild.members if member.status != discord.Status.offline)

        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        categories = len(guild.categories)
        stage_channels = len(guild.stage_channels)
        threads = len(guild.threads)
        forums = sum(1 for channel in guild.channels if isinstance(channel, discord.ForumChannel))
        total_channels = text_channels + voice_channels + stage_channels + forums

        role_mentions = [role.mention for role in reversed(guild.roles) if role.name != "@everyone"]
        roles_preview = ", ".join(role_mentions[:20])
        if len(role_mentions) > 20:
            roles_preview += f" *+{len(role_mentions) - 20} more*"
        roles_display = roles_preview[:1024] if roles_preview else "None"

        animated_emoji = sum(1 for emoji in guild.emojis if emoji.animated)
        static_emoji = len(guild.emojis) - animated_emoji
        boost_count = guild.premium_subscription_count or 0
        boosters = len(guild.premium_subscribers)

        embed_color = guild.me.color if guild.me.color != discord.Color.default() else Colors.INFO
        embed = discord.Embed(color=embed_color)

        if guild.icon:
            embed.set_author(name=guild.name, icon_url=guild.icon.url)
            embed.set_thumbnail(url=guild.icon.url)
        else:
            embed.set_author(name=guild.name)

        if guild.banner:
            embed.set_image(url=guild.banner.url)

        embed.add_field(name="Owner", value=guild.owner.mention if guild.owner else "Unknown", inline=True)
        embed.add_field(name="Server ID", value=f"`{guild.id}`", inline=True)
        embed.add_field(
            name="Created",
            value=(
                f"{discord.utils.format_dt(guild.created_at, style='F')}\n"
                f"{discord.utils.format_dt(guild.created_at, style='R')}"
            ),
            inline=False,
        )
        embed.add_field(
            name=f"Members ({guild.member_count})",
            value=f"Humans: **{humans}**\nBots: **{bots}**\nOnline: **{online}**",
            inline=True,
        )

        channel_lines = [
            f"Text: **{text_channels}**",
            f"Voice: **{voice_channels}**",
            f"Categories: **{categories}**",
        ]
        if threads:
            channel_lines.append(f"Threads: **{threads}**")
        if stage_channels:
            channel_lines.append(f"Stage: **{stage_channels}**")
        if forums:
            channel_lines.append(f"Forums: **{forums}**")

        embed.add_field(name=f"Channels ({total_channels})", value="\n".join(channel_lines), inline=True)
        embed.add_field(
            name=f"Boosts — Level {guild.premium_tier}",
            value=f"`{_build_boost_bar(boost_count)}`\n**{boost_count}** boosts from **{boosters}** booster(s)",
            inline=False,
        )
        embed.add_field(
            name=f"Emoji ({len(guild.emojis)})",
            value=f"Static: **{static_emoji}**\nAnimated: **{animated_emoji}**",
            inline=True,
        )
        embed.add_field(
            name=f"Stickers ({len(guild.stickers)})",
            value=f"**{len(guild.stickers)}** / {guild.sticker_limit}",
            inline=True,
        )
        embed.add_field(
            name="Security",
            value="\n".join(
                (
                    f"Verification: **{VERIFICATION_LABELS.get(guild.verification_level, 'Unknown')}**",
                    f"Content Filter: **{CONTENT_FILTER_LABELS.get(guild.explicit_content_filter, 'Unknown')}**",
                    f"NSFW Level: **{NSFW_LABELS.get(guild.nsfw_level, 'Unknown')}**",
                    f"2FA Requirement: **{MFA_LABELS.get(guild.mfa_level, 'Unknown')}**",
                )
            ),
            inline=False,
        )
        embed.add_field(name=f"Roles ({len(role_mentions)})", value=roles_display, inline=False)

        if guild.features:
            formatted_features = ", ".join(f.replace("_", " ").title() for f in guild.features)[:1024]
            embed.add_field(name="Server Features", value=formatted_features, inline=False)

        if guild.system_channel:
            embed.add_field(name="System Channel", value=guild.system_channel.mention, inline=True)
        if guild.rules_channel:
            embed.add_field(name="Rules Channel", value=guild.rules_channel.mention, inline=True)
        if guild.public_updates_channel:
            embed.add_field(name="Updates Channel", value=guild.public_updates_channel.mention, inline=True)

        embed.add_field(name="Preferred Locale", value=str(guild.preferred_locale), inline=True)
        embed.set_footer(
            text=f"Requested by {interaction.user} • {guild.name}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="invite", description="Create a server invite link")
    @app_commands.guild_only()
    @app_commands.describe(duration="How long the invite should last (default: 1 day)")
    @app_commands.choices(duration=INVITE_DURATION_CHOICES)
    async def create_invite(self, interaction: discord.Interaction, duration: int = 86400) -> None:
        await interaction.response.defer()
        channel = interaction.channel

        if not isinstance(channel, INVITABLE_CHANNELS):
            await interaction.followup.send(
                embed=error_embed("I cannot create an invite for this type of channel.")
            )
            return

        invite = await channel.create_invite(max_age=duration, unique=True)
        if duration == 0:
            duration_text = "Never expires"
        else:
            created_at = invite.created_at or discord.utils.utcnow()
            expires_at = int(created_at.timestamp() + duration)
            duration_text = f"Expires <t:{expires_at}:R>"

        embed = discord.Embed(
            title="Invite Created",
            description=f"**Link:** {invite.url}\n\n**Channel:** {channel.mention}\n**Duration:** {duration_text}",
            color=Colors.INFO,
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(User(bot))