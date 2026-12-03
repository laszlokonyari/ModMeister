from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands
from discord.utils import get

from database import db
from embeds import Colors

HELP_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "General",
        "\n".join(
            (
                "`/ping` - Check if the bot is alive",
                "`/echo` - Echo back a message",
                "`/help` - Display all bot commands",
                "`/roll` - Random integer between a range",
                "`/roll_f` - Random float between 0 and 1",
                "`/avatar` - Display a user's avatar",
                "`/roles` - Display a user's roles",
                "`/serverinfo` - Display detailed server information",
                "`/invite` - Create a server invite link",
            )
        ),
    ),
    (
        "AI",
        "\n".join(
            (
                "`/gpt` - Ask ChatGPT",
                "`/gemini` - Ask Gemini",
            )
        ),
    ),
    (
        "Moderation",
        "\n".join(
            (
                "`/admin kick` - Kick a member",
                "`/admin ban` - Ban a member",
                "`/admin unban` - Unban a member",
                "`/admin mute` - Timeout a member for a set duration",
                "`/admin unmute` - Remove a timeout from a member",
                "`/admin warn` - Issue a warning to a member",
                "`/admin warnings` - View all warnings for a member",
                "`/admin clear_warnings` - Clear all or a specific warning",
            )
        ),
    ),
    (
        "Punishment System",
        "\n".join(
            (
                "`/admin punishment view` - View auto-punishment settings",
                "`/admin punishment set` - Configure warning thresholds",
            )
        ),
    ),
    (
        "Admin Management",
        "\n".join(
            (
                "`/admin add` - Grant admin to a user",
                "`/admin remove` - Revoke admin from a user",
                "`/admin userinfo` - Full profile and history of a user",
            )
        ),
    ),
    (
        "Roles",
        "\n".join(
            (
                "`/admin role give` - Give a role to a user or everyone",
                "`/admin role take` - Remove a role from a user or everyone",
                "`/admin role clear` - Delete all deletable roles",
            )
        ),
    ),
    (
        "Channels & Categories",
        "\n".join(
            (
                "`/admin channel new_text` - Create a text channel",
                "`/admin channel del_text` - Delete a text channel",
                "`/admin channel new_voice` - Create a voice channel",
                "`/admin channel del_voice` - Delete a voice channel",
                "`/admin channel new_category` - Create a category",
                "`/admin channel del_category` - Delete a category",
                "`/admin channel new_private_category` - Create an admin-only category",
            )
        ),
    ),
    (
        "Music",
        "\n".join(
            (
                "`/play` - Play a SoundCloud or Spotify track/playlist",
                "`/pause` - Pause the current track",
                "`/resume` - Resume the paused track",
                "`/skip` - Skip the current track",
                "`/stop` - Stop playback and disconnect",
                "`/queue` - Show the current queue",
                "`/nowplaying` - Show what's currently playing",
                "`/loop` - Toggle looping the current track",
                "`/volume` - Set playback volume (0-100)",
            )
        ),
    ),
    (
        "Server",
        "\n".join(
            (
                "`/admin server setup` - Wipe and rebuild a basic server layout",
                "`/admin server wipe` - Delete all channels and categories",
                "`/admin server set_welcome` - Set the welcome channel",
                "`/admin server sync` - Sync slash commands to this server",
            )
        ),
    ),
)


class Core(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description="Check if the bot is alive")
    async def ping(self, interaction: discord.Interaction) -> None:
        latency_ms = round(self.bot.latency * 1000)
        embed = discord.Embed(description=f"Pong! **{latency_ms}ms**", color=Colors.INFO)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="echo", description="Echoes back your message")
    async def echo(self, interaction: discord.Interaction, text: str) -> None:
        embed = discord.Embed(description=text, color=Colors.INFO)
        embed.set_footer(text=f"Sent by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="help", description="Display all bot commands")
    async def help_command(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(title="ModMeister — Command Reference", color=Colors.INFO)
        if self.bot.user:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)

        for name, value in HELP_SECTIONS:
            embed.add_field(name=name, value=value, inline=False)

        embed.set_footer(text="ModMeister 2026")
        await interaction.response.send_message(embed=embed)


class EventsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        channel_id = db.get_welcome_channel_id(member.guild.id)
        welcome_channel = member.guild.get_channel(channel_id) if channel_id else None

        if isinstance(welcome_channel, discord.TextChannel):
            embed = discord.Embed(
                description=f"Welcome to **{member.guild.name}**, {member.mention}! Glad to have you here.",
                color=Colors.WELCOME,
            )
            embed.set_author(name="New Member", icon_url=member.display_avatar.url)
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"Member #{member.guild.member_count}")
            await welcome_channel.send(embed=embed)

        db.add_member(member.guild.id, member.id)

        member_role = get(member.guild.roles, name="Member")
        if member_role:
            try:
                await member.add_roles(member_role)
            except discord.Forbidden:
                pass

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        channel = get(member.guild.text_channels, name="leavers") or member.guild.system_channel
        if channel:
            embed = discord.Embed(
                description=f"**{member.name}** has left the server. See you around!",
                color=Colors.LEAVE,
            )
            embed.set_author(name="Member Left", icon_url=member.display_avatar.url)
            embed.set_thumbnail(url=member.display_avatar.url)
            await channel.send(embed=embed)

        db.remove_member(member.guild.id, member.id)
        db.remove_admin(member.guild.id, member.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Core(bot))
    await bot.add_cog(EventsCog(bot))