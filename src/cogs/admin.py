from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import os

import discord
from discord import app_commands
from discord.ext import commands

from database import PunishmentConfig, db
from embeds import Colors, error_embed, info_embed, success_embed, warning_embed

STATUS_LABELS: dict[discord.Status, str] = {
    discord.Status.online: "Online",
    discord.Status.idle: "Idle",
    discord.Status.dnd: "Do Not Disturb",
    discord.Status.offline: "Offline",
}

KEY_PERMISSIONS: tuple[tuple[str, str], ...] = (
    ("administrator", "Administrator"),
    ("manage_guild", "Manage Server"),
    ("manage_roles", "Manage Roles"),
    ("manage_channels", "Manage Channels"),
    ("ban_members", "Ban Members"),
    ("kick_members", "Kick Members"),
    ("moderate_members", "Timeout Members"),
)

ABOUT_CHANNELS = ("welcome", "rules", "roles", "server", "channels", "leavers")
TEXT_CHANNELS = ("chat", "images", "videos", "music", "links", "games")
VOICE_CHANNELS: tuple[tuple[str, int | None], ...] = (
    ("Voice Public", None),
    ("Voice Trio", 3),
    ("Voice Duo", 2),
    ("Voice AFK", None),
)

MAX_TIMEOUT_MINUTES = 40320


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    admin = app_commands.Group(name="admin", description="Commands for administrators", guild_only=True)
    channel = app_commands.Group(name="channel", description="Manage channels and categories", parent=admin)
    role = app_commands.Group(name="role", description="Manage server roles", parent=admin)
    punishment = app_commands.Group(name="punishment", description="Manage auto-punishment settings", parent=admin)
    server = app_commands.Group(name="server", description="Server management commands", parent=admin)

    def _is_owner(self, interaction: discord.Interaction) -> bool:
        return interaction.guild is not None and interaction.user.id == interaction.guild.owner_id

    def _is_admin(self, interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            return False
        return self._is_owner(interaction) or db.is_admin(interaction.guild.id, interaction.user.id)

    async def _ensure_admin(self, interaction: discord.Interaction, action: str) -> bool:
        if self._is_admin(interaction):
            return True
        await interaction.response.send_message(
            embed=error_embed(f"You don't have permission to {action}."),
            ephemeral=True,
        )
        return False

    async def _ensure_owner(self, interaction: discord.Interaction, action: str) -> bool:
        if self._is_owner(interaction):
            return True
        await interaction.response.send_message(
            embed=error_embed(f"Only the server owner can {action}."),
            ephemeral=True,
        )
        return False

    async def _execute_auto_punishment(
        self,
        user: discord.Member,
        punishment_type: str,
        reason: str,
        mute_minutes: int,
    ) -> bool:
        audit_reason = f"[AUTO] {reason}"
        try:
            if punishment_type == "mute":
                muted_until = discord.utils.utcnow() + timedelta(minutes=mute_minutes)
                await user.timeout(muted_until, reason=audit_reason)
            elif punishment_type == "kick":
                await user.kick(reason=audit_reason)
            elif punishment_type == "ban":
                await user.ban(reason=audit_reason)
            return True
        except Exception as exc:
            logging.warning("Could not execute %s punishment: %s", punishment_type, exc)
            return False

    async def _modify_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        user: discord.Member | None,
        *,
        grant: bool,
    ) -> None:
        action_label = "give roles" if grant else "take roles"
        if not await self._ensure_admin(interaction, action_label):
            return

        if role.name == "Admin" and not self._is_owner(interaction):
            verb = "give" if grant else "remove"
            await interaction.response.send_message(
                embed=error_embed(f"Only the server owner can {verb} the Admin role."),
                ephemeral=True,
            )
            return

        if user is not None:
            if grant:
                await user.add_roles(role)
                message = f"Gave {role.mention} to {user.mention}."
            else:
                await user.remove_roles(role)
                message = f"Removed {role.mention} from {user.mention}."

            embed = success_embed(message, actor=interaction.user, thumbnail_url=user.display_avatar.url)
            await interaction.response.send_message(embed=embed)
            return

        await interaction.response.defer()
        progress_title = f"Distributing {role.name}..." if grant else f"Removing {role.name}..."
        progress_desc = (
            f"Giving **{role.name}** to all members. This may take a while."
            if grant
            else f"Removing **{role.name}** from all members. This may take a while."
        )
        await interaction.followup.send(embed=info_embed(progress_title, progress_desc))

        succeeded = 0
        failed = 0
        for member in interaction.guild.members:
            try:
                if grant:
                    await member.add_roles(role)
                else:
                    await member.remove_roles(role)
                succeeded += 1
                await asyncio.sleep(0.5)
            except discord.Forbidden:
                failed += 1

        done_message = (
            f"Finished distributing **{role.name}**."
            if grant
            else f"Finished removing **{role.name}**."
        )
        result_embed = success_embed(done_message, actor=interaction.user)
        result_embed.add_field(name="Succeeded", value=str(succeeded), inline=True)
        if failed > 0:
            result_embed.add_field(name="Failed", value=str(failed), inline=True)
        await interaction.followup.send(embed=result_embed)

    async def _wipe_guild(self, guild: discord.Guild, exclude_channel_id: int | None = None) -> None:
        for channel in list(guild.channels):
            if channel.id == exclude_channel_id:
                continue
            try:
                await channel.delete()
            except Exception as exc:
                logging.warning("Could not delete channel %s: %s", channel.name, exc)

        for category in list(guild.categories):
            try:
                await category.delete()
            except Exception as exc:
                logging.warning("Could not delete category %s: %s", category.name, exc)

    @admin.command(name="kick", description="Kick a member")
    async def kick(self, interaction: discord.Interaction, user: discord.Member, reason: str) -> None:
        if not await self._ensure_admin(interaction, "kick members"):
            return

        await user.kick(reason=reason)
        embed = success_embed(
            f"{user.mention} has been kicked.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        embed.add_field(name="Reason", value=reason, inline=False)
        await interaction.response.send_message(embed=embed)

    @admin.command(name="ban", description="Ban a member")
    async def ban(self, interaction: discord.Interaction, user: discord.User, reason: str) -> None:
        if not await self._ensure_admin(interaction, "ban members"):
            return

        await interaction.guild.ban(user, reason=reason)
        embed = success_embed(
            f"{user.mention} has been banned.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        embed.add_field(name="Reason", value=reason, inline=False)
        await interaction.response.send_message(embed=embed)

    @admin.command(name="unban", description="Unban a member")
    async def unban(self, interaction: discord.Interaction, user: discord.User) -> None:
        if not await self._ensure_admin(interaction, "unban members"):
            return

        await interaction.guild.unban(user)
        embed = success_embed(
            f"{user.mention} has been unbanned.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="mute", description="Mute a member for a specific number of minutes (Timeout)")
    async def mute(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        minutes: int,
        reason: str,
    ) -> None:
        if not await self._ensure_admin(interaction, "mute members"):
            return

        if not 1 <= minutes <= MAX_TIMEOUT_MINUTES:
            await interaction.response.send_message(
                embed=error_embed(f"Duration must be between 1 and {MAX_TIMEOUT_MINUTES} minutes."),
                ephemeral=True,
            )
            return

        muted_until = discord.utils.utcnow() + timedelta(minutes=minutes)
        await user.timeout(muted_until, reason=reason)

        embed = success_embed(
            f"{user.mention} has been muted for **{minutes} minute(s)**.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        embed.add_field(name="Reason", value=reason, inline=False)
        embed.add_field(name="Expires", value=discord.utils.format_dt(muted_until, style="R"), inline=True)
        await interaction.response.send_message(embed=embed)

    @admin.command(name="unmute", description="Unmute a member")
    async def unmute(self, interaction: discord.Interaction, user: discord.Member) -> None:
        if not await self._ensure_admin(interaction, "unmute members"):
            return

        await user.timeout(None)
        embed = success_embed(
            f"{user.mention} has been unmuted.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="add", description="Add an admin")
    async def add(self, interaction: discord.Interaction, user: discord.User) -> None:
        if not await self._ensure_owner(interaction, "add admins"):
            return

        db.add_admin(interaction.guild.id, user.id)
        role = discord.utils.get(interaction.guild.roles, name="Admin")
        if role is None:
            role = await interaction.guild.create_role(
                name="Admin",
                color=discord.Color.red(),
                permissions=discord.Permissions(administrator=True),
                hoist=True,
                mentionable=True,
            )

        member = interaction.guild.get_member(user.id)
        if member is not None:
            await member.add_roles(role)

        embed = success_embed(
            f"{user.mention} has been added as an Admin.",
            actor=interaction.user,
            footer_prefix="Added by",
            thumbnail_url=user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="remove", description="Remove an admin")
    async def remove(self, interaction: discord.Interaction, user: discord.User) -> None:
        if not await self._ensure_owner(interaction, "remove admins"):
            return

        db.remove_admin(interaction.guild.id, user.id)
        role = discord.utils.get(interaction.guild.roles, name="Admin")
        member = interaction.guild.get_member(user.id)
        if role is not None and member is not None:
            await member.remove_roles(role)

        embed = success_embed(
            f"{user.mention} has been removed as an Admin.",
            actor=interaction.user,
            footer_prefix="Removed by",
            thumbnail_url=user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="warn", description="Issue a warning to a member")
    async def warn(self, interaction: discord.Interaction, user: discord.Member, reason: str) -> None:
        if not await self._ensure_admin(interaction, "warn members"):
            return

        total_warnings = db.add_warning(interaction.guild_id, user.id, reason, interaction.user.id)
        config = db.get_punishment_config(interaction.guild_id)

        punishment_type: str | None = None
        punishment_reason = ""
        punishment_note: str | None = None

        if total_warnings >= config.ban_threshold:
            punishment_type = "ban"
            punishment_reason = f"Reached {config.ban_threshold} warnings"
            punishment_note = f"**BAN** — User reached {config.ban_threshold} warning threshold"
        elif total_warnings >= config.kick_threshold:
            punishment_type = "kick"
            punishment_reason = f"Reached {config.kick_threshold} warnings"
            punishment_note = f"**KICK** — User reached {config.kick_threshold} warning threshold"
        elif total_warnings >= config.mute_threshold:
            punishment_type = "mute"
            punishment_reason = f"Reached {config.mute_threshold} warnings"
            punishment_note = f"**MUTE** — User reached {config.mute_threshold} warning threshold"

        dm_embed = warning_embed(f"You received a warning in {interaction.guild.name}")
        dm_embed.add_field(name="Reason", value=reason, inline=False)
        dm_embed.add_field(name="Total Warnings", value=str(total_warnings), inline=True)
        if punishment_note:
            dm_embed.add_field(name="Auto-Action Applied", value=punishment_note, inline=False)
        dm_embed.set_footer(text=f"Issued by {interaction.user}")

        try:
            await user.send(embed=dm_embed)
        except discord.Forbidden:
            pass

        if punishment_type is not None:
            await self._execute_auto_punishment(user, punishment_type, punishment_reason, config.mute_minutes)

        embed = warning_embed("Warning Issued", thumbnail_url=user.display_avatar.url)
        embed.set_author(name=str(user), icon_url=user.display_avatar.url)
        embed.add_field(name="Member", value=user.mention, inline=True)
        embed.add_field(name="Total Warnings", value=str(total_warnings), inline=True)
        embed.add_field(name="Reason", value=reason, inline=False)
        if punishment_note:
            embed.add_field(name="Auto-Punishment", value=punishment_note, inline=False)
        embed.set_footer(
            text=f"Warned by {interaction.user} • ID: {user.id}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="warnings", description="View all warnings for a member")
    async def warnings(self, interaction: discord.Interaction, user: discord.Member) -> None:
        if not await self._ensure_admin(interaction, "view warnings"):
            return

        records = db.get_warnings(interaction.guild_id, user.id)
        if not records:
            embed = info_embed(
                f"No warnings for {user}",
                f"{user.mention} has a clean record.",
                actor=interaction.user,
                thumbnail_url=user.display_avatar.url,
            )
            await interaction.response.send_message(embed=embed)
            return

        embed = warning_embed(f"Warnings - {user}", thumbnail_url=user.display_avatar.url)
        for record in records[:25]:
            embed.add_field(
                name=f"#{record.warning_id} • {record.timestamp}",
                value=f"**Reason:** {record.reason}\n**By:** <@{record.warned_by}>",
                inline=False,
            )
        footer_note = f"Showing 25 of {len(records)}" if len(records) > 25 else f"Total: {len(records)} warning(s)"
        embed.set_footer(
            text=f"{footer_note} • Requested by {interaction.user}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="clear_warnings", description="Clear warnings for a member - all or a specific one by ID")
    async def clear_warnings(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        warning_id: int | None = None,
    ) -> None:
        if not await self._ensure_admin(interaction, "clear warnings"):
            return

        if warning_id is not None:
            deleted = db.delete_warning(interaction.guild_id, user.id, warning_id)
            if not deleted:
                await interaction.response.send_message(
                    embed=error_embed(f"Warning `#{warning_id}` not found for {user.mention}."),
                    ephemeral=True,
                )
                return

            remaining = db.get_warning_count(interaction.guild_id, user.id)
            embed = success_embed(
                f"Warning `#{warning_id}` removed from {user.mention}.",
                actor=interaction.user,
                thumbnail_url=user.display_avatar.url,
            )
            embed.add_field(name="Remaining Warnings", value=str(remaining), inline=True)
            await interaction.response.send_message(embed=embed)
            return

        cleared = db.clear_warnings(interaction.guild_id, user.id)
        if cleared == 0:
            await interaction.response.send_message(
                embed=error_embed(f"{user.mention} has no warnings to clear."),
                ephemeral=True,
            )
            return

        embed = success_embed(
            f"All **{cleared}** warning(s) cleared for {user.mention}.",
            actor=interaction.user,
            thumbnail_url=user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    @admin.command(name="userinfo", description="Display full information about a user")
    async def userinfo(self, interaction: discord.Interaction, user: discord.Member) -> None:
        if not await self._ensure_admin(interaction, "look up user info"):
            return

        await interaction.response.defer()

        warning_records = db.get_warnings(interaction.guild_id, user.id)
        account_age_days = (discord.utils.utcnow() - user.created_at).days
        created_text = (
            f"{discord.utils.format_dt(user.created_at, style='F')}\n"
            f"{discord.utils.format_dt(user.created_at, style='R')} — {account_age_days} days old"
        )

        if user.joined_at is not None:
            days_after_creation = (user.joined_at - user.created_at).days
            rejoin_note = (
                f"\nJoined {days_after_creation} days after account creation — may have left & rejoined."
                if days_after_creation > 30
                else ""
            )
            joined_text = (
                f"{discord.utils.format_dt(user.joined_at, style='F')}\n"
                f"{discord.utils.format_dt(user.joined_at, style='R')}{rejoin_note}"
            )
        else:
            joined_text = "Unknown"

        roles = [role.mention for role in reversed(user.roles) if role.name != "@everyone"]
        roles_display = ", ".join(roles)[:1024] if roles else "None"

        key_perms = [
            label
            for attr, label in KEY_PERMISSIONS
            if getattr(user.guild_permissions, attr, False)
        ]
        perms_display = ", ".join(key_perms) if key_perms else "None"

        embed_color = user.color if user.color != discord.Color.default() else Colors.INFO
        embed = discord.Embed(color=embed_color)
        author_label = f"{user} [BOT]" if user.bot else str(user)
        embed.set_author(name=author_label, icon_url=user.display_avatar.url)
        embed.set_thumbnail(url=user.display_avatar.url)

        embed.add_field(name="Display Name", value=user.display_name, inline=True)
        embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
        embed.add_field(name="Status", value=STATUS_LABELS.get(user.status, "Unknown"), inline=True)
        embed.add_field(name="Account Created", value=created_text, inline=False)
        embed.add_field(name="Joined Server", value=joined_text, inline=False)

        if user.timed_out_until and user.timed_out_until > discord.utils.utcnow():
            embed.add_field(
                name="Timed Out",
                value=f"Expires {discord.utils.format_dt(user.timed_out_until, style='R')}",
                inline=False,
            )

        embed.add_field(name="Activity", value=str(user.activity) if user.activity else "None", inline=True)
        embed.add_field(name="Key Permissions", value=perms_display, inline=False)
        embed.add_field(name=f"Roles ({len(roles)})", value=roles_display, inline=False)

        if warning_records:
            lines = [
                f"`{rec.timestamp}` — {rec.reason} (by <@{rec.warned_by}>)"
                for rec in warning_records[:5]
            ]
            if len(warning_records) > 5:
                lines.append(f"*...and {len(warning_records) - 5} more*")
            embed.add_field(name=f"Warnings ({len(warning_records)})", value="\n".join(lines), inline=False)
        else:
            embed.add_field(name="Warnings", value="None", inline=False)

        embed.set_footer(
            text=f"Requested by {interaction.user} • {interaction.guild.name}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.followup.send(embed=embed)

    @channel.command(name="new_text", description="Create a new text channel")
    async def new_text_ch(
        self,
        interaction: discord.Interaction,
        ch_name: str,
        ch_cat: discord.CategoryChannel,
    ) -> None:
        if not await self._ensure_admin(interaction, "create text channels"):
            return

        await interaction.guild.create_text_channel(ch_name, category=ch_cat)
        embed = success_embed(
            f"Text channel **#{ch_name}** created in **{ch_cat.name}**.",
            actor=interaction.user,
            footer_prefix="Created by",
        )
        await interaction.response.send_message(embed=embed)

    @channel.command(name="del_text", description="Delete a text channel")
    async def del_text_ch(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if not await self._ensure_admin(interaction, "delete text channels"):
            return

        name = channel.name
        embed = success_embed(
            f"Text channel **#{name}** has been deleted.",
            actor=interaction.user,
            footer_prefix="Deleted by",
        )
        if channel.id == interaction.channel_id:
            await interaction.response.send_message(embed=embed)
            await channel.delete()
            return

        await channel.delete()
        await interaction.response.send_message(embed=embed)

    @channel.command(name="new_voice", description="Create a new voice channel")
    async def new_voice_ch(
        self,
        interaction: discord.Interaction,
        ch_name: str,
        ch_cat: discord.CategoryChannel,
    ) -> None:
        if not await self._ensure_admin(interaction, "create voice channels"):
            return

        await interaction.guild.create_voice_channel(ch_name, category=ch_cat)
        embed = success_embed(
            f"Voice channel **{ch_name}** created in **{ch_cat.name}**.",
            actor=interaction.user,
            footer_prefix="Created by",
        )
        await interaction.response.send_message(embed=embed)

    @channel.command(name="del_voice", description="Delete a voice channel")
    async def del_voice_ch(self, interaction: discord.Interaction, channel: discord.VoiceChannel) -> None:
        if not await self._ensure_admin(interaction, "delete voice channels"):
            return

        name = channel.name
        await channel.delete()
        embed = success_embed(
            f"Voice channel **{name}** has been deleted.",
            actor=interaction.user,
            footer_prefix="Deleted by",
        )
        await interaction.response.send_message(embed=embed)

    @channel.command(name="new_category", description="Create a new category")
    async def new_category(self, interaction: discord.Interaction, name: str) -> None:
        if not await self._ensure_admin(interaction, "create categories"):
            return

        await interaction.guild.create_category(name=name)
        embed = success_embed(
            f"Category **{name}** has been created.",
            actor=interaction.user,
            footer_prefix="Created by",
        )
        await interaction.response.send_message(embed=embed)

    @channel.command(name="del_category", description="Delete a category")
    async def del_category(self, interaction: discord.Interaction, category: discord.CategoryChannel) -> None:
        if not await self._ensure_admin(interaction, "delete categories"):
            return

        name = category.name
        await category.delete()
        embed = success_embed(
            f"Category **{name}** has been deleted.",
            actor=interaction.user,
            footer_prefix="Deleted by",
        )
        await interaction.response.send_message(embed=embed)

    @channel.command(name="new_private_category", description="Create a new admin-only private category")
    async def new_private_category(self, interaction: discord.Interaction, name: str) -> None:
        if not await self._ensure_admin(interaction, "create private categories"):
            return

        guild = interaction.guild
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False)
        }
        admin_role = discord.utils.get(guild.roles, name="Admin")
        if admin_role is not None:
            overwrites[admin_role] = discord.PermissionOverwrite(view_channel=True)

        await guild.create_category(name, overwrites=overwrites)
        embed = success_embed(
            f"Private category **{name}** has been created.\nVisible to Admins only.",
            actor=interaction.user,
            footer_prefix="Created by",
        )
        await interaction.response.send_message(embed=embed)

    @role.command(name="give", description="Give a role to a user (or everyone)")
    async def give_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        user: discord.Member | None = None,
    ) -> None:
        await self._modify_role(interaction, role, user, grant=True)

    @role.command(name="take", description="Remove a role from a user (or everyone)")
    async def take_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        user: discord.Member | None = None,
    ) -> None:
        await self._modify_role(interaction, role, user, grant=False)

    @role.command(name="clear", description="Deletes all deletable roles")
    async def clear_roles(self, interaction: discord.Interaction) -> None:
        if not await self._ensure_admin(interaction, "wipe roles"):
            return

        await interaction.response.defer()
        bot_top_role = interaction.guild.me.top_role
        deletable_roles = [
            role
            for role in interaction.guild.roles
            if not role.is_default() and not role.managed and role < bot_top_role
        ]

        deleted_count = 0
        for role in reversed(deletable_roles):
            try:
                await role.delete()
                deleted_count += 1
                await asyncio.sleep(0.2)
            except Exception:
                continue

        embed = success_embed(f"Deleted **{deleted_count}** role(s).", actor=interaction.user)
        await interaction.followup.send(embed=embed)

    @punishment.command(name="view", description="View the current punishment escalation settings")
    async def punishment_view(self, interaction: discord.Interaction) -> None:
        if not await self._ensure_admin(interaction, "view punishment settings"):
            return

        config = db.get_punishment_config(interaction.guild_id)
        embed = info_embed(
            "Punishment Escalation Settings",
            "Auto-punishment tiers for warning system",
            actor=interaction.user,
        )
        embed.add_field(
            name="Mute Tier",
            value=f"Threshold: **{config.mute_threshold}** warnings\nDuration: **{config.mute_minutes}** minutes",
            inline=False,
        )
        embed.add_field(name="Kick Tier", value=f"Threshold: **{config.kick_threshold}** warnings", inline=False)
        embed.add_field(name="Ban Tier", value=f"Threshold: **{config.ban_threshold}** warnings", inline=False)
        await interaction.response.send_message(embed=embed)

    @punishment.command(name="set", description="Configure punishment escalation thresholds")
    async def punishment_set(
        self,
        interaction: discord.Interaction,
        mute_warnings: int,
        mute_minutes: int,
        kick_warnings: int,
        ban_warnings: int,
    ) -> None:
        if not await self._ensure_owner(interaction, "configure punishment settings"):
            return

        if not (0 < mute_warnings < kick_warnings < ban_warnings) or not 1 <= mute_minutes <= MAX_TIMEOUT_MINUTES:
            await interaction.response.send_message(
                embed=error_embed(
                    f"Thresholds must be positive and ascending (mute < kick < ban), with mute minutes between 1 and {MAX_TIMEOUT_MINUTES}."
                ),
                ephemeral=True,
            )
            return

        config = PunishmentConfig(
            mute_threshold=mute_warnings,
            mute_minutes=mute_minutes,
            kick_threshold=kick_warnings,
            ban_threshold=ban_warnings,
        )
        db.set_punishment_config(interaction.guild_id, config)

        embed = success_embed(
            "Punishment escalation settings updated.",
            actor=interaction.user,
            footer_prefix="Set by",
        )
        embed.add_field(name="Mute", value=f"{mute_warnings} warnings → {mute_minutes} min timeout", inline=False)
        embed.add_field(name="Kick", value=f"{kick_warnings} warnings → Remove from server", inline=False)
        embed.add_field(name="Ban", value=f"{ban_warnings} warnings → Ban from server", inline=False)
        await interaction.response.send_message(embed=embed)

    @server.command(name="setup", description="Sets up a basic server model with categories and channels")
    async def setup_server(self, interaction: discord.Interaction) -> None:
        if not await self._ensure_admin(interaction, "run a server setup"):
            return

        await interaction.response.defer(ephemeral=False)
        guild = interaction.guild
        await self._wipe_guild(guild, exclude_channel_id=interaction.channel.id)

        about_category = await guild.create_category(name="About")
        await interaction.followup.send(embed=success_embed("Category **About** created."))

        text_category = await guild.create_category(name="Text")
        await interaction.followup.send(embed=success_embed("Category **Text** created."))

        voice_category = await guild.create_category(name="Voice")
        await interaction.followup.send(embed=success_embed("Category **Voice** created."))

        read_only_overwrites = {
            guild.default_role: discord.PermissionOverwrite(send_messages=False, view_channel=True),
            guild.me: discord.PermissionOverwrite(send_messages=True, view_channel=True),
        }

        for name in ABOUT_CHANNELS:
            await guild.create_text_channel(name=name, category=about_category, overwrites=read_only_overwrites)
            await interaction.followup.send(embed=success_embed(f"**#{name}** created in **About**."))

        for name in TEXT_CHANNELS:
            await guild.create_text_channel(name=name, category=text_category)
            await interaction.followup.send(embed=success_embed(f"**#{name}** created in **Text**."))

        for name, user_limit in VOICE_CHANNELS:
            await guild.create_voice_channel(name=name, category=voice_category, user_limit=user_limit or 0)
            await interaction.followup.send(embed=success_embed(f"**{name}** created in **Voice**."))

        try:
            await interaction.channel.delete()
        except Exception as exc:
            logging.warning("Could not delete setup channel: %s", exc)

    @server.command(name="wipe", description="Delete every category and every channel in the server")
    async def wipe(self, interaction: discord.Interaction) -> None:
        if not await self._ensure_admin(interaction, "wipe the server"):
            return

        await interaction.response.defer(ephemeral=False)
        await self._wipe_guild(interaction.guild, exclude_channel_id=interaction.channel.id)
        await interaction.followup.send(embed=success_embed("Server has been wiped."))

    @server.command(name="set_welcome", description="Set the channel for welcome messages")
    @app_commands.describe(channel="The channel where welcome messages will be sent")
    async def set_welcome_channel(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if not await self._ensure_admin(interaction, "set the welcome channel"):
            return

        db.set_welcome_channel_id(interaction.guild_id, channel.id)
        await interaction.response.send_message(
            embed=success_embed(f"Welcome channel has been set to {channel.mention}.")
        )

    @server.command(name="sync", description="[Owner] Manually sync slash commands with Discord")
    async def sync_commands(self, interaction: discord.Interaction) -> None:
        if not await self._ensure_owner(interaction, "sync slash commands"):
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        env_guild_id = os.getenv("GUILD")

        if env_guild_id and env_guild_id.isdigit() and int(env_guild_id) == interaction.guild_id:
            self.bot.tree.copy_global_to(guild=interaction.guild)
            synced = await self.bot.tree.sync(guild=interaction.guild)
            message = f"Synced **{len(synced)}** command(s) to this server."
        else:
            self.bot.tree.clear_commands(guild=interaction.guild)
            await self.bot.tree.sync(guild=interaction.guild)
            synced = await self.bot.tree.sync()
            message = f"Cleared stale server commands and synced **{len(synced)}** global command(s)."

        await interaction.followup.send(embed=success_embed(message))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))