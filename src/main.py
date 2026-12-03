from __future__ import annotations

import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from database import db
from embeds import error_embed

load_dotenv()

TOKEN = os.getenv("TOKEN")
GUILD_ID = os.getenv("GUILD")

EXTENSIONS = (
    "cogs.core",
    "cogs.admin",
    "cogs.user",
    "cogs.music",
)


class ModMeisterBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned_or("!"),
            intents=discord.Intents.all(),
            activity=discord.Game(name="/help"),
        )
        self._cleared_stale_guild_commands = False
        self.tree.on_error = self.on_app_command_error

    async def setup_hook(self) -> None:
        for extension in EXTENSIONS:
            await self.load_extension(extension)

        if GUILD_ID and GUILD_ID.isdigit():
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            logging.info("Synced commands to guild %s", GUILD_ID)
        else:
            await self.tree.sync()
            logging.info("Synced global commands")

    async def on_ready(self) -> None:
        if not self._cleared_stale_guild_commands and not (GUILD_ID and GUILD_ID.isdigit()):
            self._cleared_stale_guild_commands = True
            for guild in self.guilds:
                self.tree.clear_commands(guild=guild)
                await self.tree.sync(guild=guild)
            logging.info("Cleared stale guild-specific commands across %d guild(s)", len(self.guilds))
        logging.info("Logged in as %s", self.user)

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.CommandNotFound):
            message = "This command is outdated. Reload Discord (Ctrl+R) or run `/admin server sync`."
        elif isinstance(error, app_commands.NoPrivateMessage):
            message = "This command can only be used inside a server."
        elif isinstance(error, app_commands.CommandInvokeError) and isinstance(error.original, discord.Forbidden):
            message = "I don't have the required permissions to perform this action."
        else:
            logging.exception("Unhandled error in command %s", interaction.command, exc_info=error)
            message = "An unexpected error occurred while running this command."

        embed = error_embed(message)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            pass

    async def close(self) -> None:
        db.close()
        await super().close()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if not TOKEN:
        raise SystemExit("Set TOKEN in your .env file first.")
    bot = ModMeisterBot()
    bot.run(TOKEN)


if __name__ == "__main__":
    main()