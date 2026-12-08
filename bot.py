from __future__ import annotations

import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from db import Database

load_dotenv()
logging.basicConfig(level=logging.INFO)

PREFIXES = ("capy ", "c ")  # "capy fish" / "c fish" (case-insensitive)


def get_prefix(_bot: commands.Bot, message: discord.Message):
    content = message.content.lower()
    for p in PREFIXES:
        if content.startswith(p):
            return message.content[:len(p)]  # keep the user's casing so it matches
    return PREFIXES


class CapycoinsBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True  # privileged: needed for "capy ..." / "c ..."
        intents.presences = True        # privileged: lets Quick Drops see who is online
        intents.members = True          # privileged: needed for join/leave events
        super().__init__(
            command_prefix=get_prefix,
            intents=intents,
            case_insensitive=True,
            strip_after_prefix=True,
            help_command=None,
        )
        self.db = Database()
        self.counting_channels: set[int] = set()  # filled in by the counting cog

    async def setup_hook(self) -> None:
        await self.db.connect()
        for ext in ("cogs.welcome", "cogs.fishing", "cogs.coinflip", "cogs.counting", "cogs.pay", "cogs.daily",
                    "cogs.leaderboard", "cogs.forage", "cogs.quickdrop"):
            await self.load_extension(ext)

        dev_guild = os.getenv("DEV_GUILD_ID")
        if dev_guild:  # instant sync to one server while developing
            guild = discord.Object(id=int(dev_guild))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:          # global sync can take up to an hour to show up
            await self.tree.sync()

    async def close(self) -> None:
        await self.db.close()
        await super().close()

    async def on_ready(self) -> None:
        user = self.user
        if user is None:
            raise RuntimeError("Bot became ready without a current user.")
        logging.info("Logged in as %s (%s)", user, user.id)

    async def on_command_error(self, ctx: commands.Context, error: Exception) -> None:
        if isinstance(error, commands.CommandNotFound):
            return  # "c something" in normal chat shouldn't trigger errors
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.reply(f"⏳ Slow down! Try again in **{error.retry_after:.0f}s**.")
            return
        if isinstance(error, commands.MissingRequiredArgument):
            command = ctx.command
            if command is None:
                logging.error("Missing-argument error without a command context: %s", error)
                return
            await ctx.reply(f"Usage: `capy {command.name} {command.signature}`")
            return
        if isinstance(error, (commands.BadArgument, commands.NoPrivateMessage)):
            command = ctx.command
            if command is None:
                logging.error("Command error without a command context: %s", error)
                return
            await ctx.reply(f"I couldn't understand that. Usage: `capy {command.name} {command.signature}`")
            return
        logging.exception("Command error", exc_info=error)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in your .env file.")
    CapycoinsBot().run(token)