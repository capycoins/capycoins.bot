from __future__ import annotations

import logging
import random
import time

import discord
from discord.ext import commands, tasks

REWARD_CENTS = 300          # 3 capycoins
MIN_ONLINE = 3              # "more than two people online"
CHECK_MINUTES = 10          # how often the bot considers a drop
DROP_CHANCE = 0.15          # chance per check (about one drop an hour on average)
MIN_GAP_MINUTES = 30        # never drop more often than this
EXPIRE_MINUTES = 10         # unclaimed drops disappear after this long
FIRE = "🔥"


class QuickDrop(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active: dict[int, dict] = {}        # message_id -> drop info
        self.last_drop: dict[int, float] = {}    # guild_id -> time of last drop

    async def cog_load(self) -> None:
        self.drop_loop.start()

    async def cog_unload(self) -> None:
        self.drop_loop.cancel()

    @tasks.loop(minutes=CHECK_MINUTES)
    async def drop_loop(self) -> None:
        try:
            await self._expire_old()
            for guild_id, channel_id in await self.bot.db.get_quickdrop_channels():
                await self._maybe_drop(guild_id, channel_id)
        except Exception:
            logging.exception("Quick drop check failed")

    @drop_loop.before_loop
    async def _wait_until_ready(self) -> None:
        await self.bot.wait_until_ready()

    async def _expire_old(self) -> None:
        now = time.monotonic()
        for message_id, info in list(self.active.items()):
            if now < info["expires"]:
                continue
            self.active.pop(message_id, None)
            channel = self.bot.get_channel(info["channel_id"])
            if channel:
                try:
                    await channel.get_partial_message(message_id).edit(
                        content="💨 The quick drop blew away... nobody caught it.")
                except discord.HTTPException:
                    pass

    async def _maybe_drop(self, guild_id: int, channel_id: int) -> None:
        guild = self.bot.get_guild(guild_id)
        channel = guild.get_channel(channel_id) if guild else None
        if channel is None:
            return
        if any(info["guild_id"] == guild_id for info in self.active.values()):
            return
        if time.monotonic() - self.last_drop.get(guild_id, -1e9) < MIN_GAP_MINUTES * 60:
            return
        online = sum(1 for m in guild.members
                     if not m.bot and m.status is not discord.Status.offline)
        if online < MIN_ONLINE or random.random() > DROP_CHANCE:
            return
        perms = channel.permissions_for(guild.me)
        if not (perms.send_messages and perms.add_reactions):
            return

        try:
            message = await channel.send(
                f"**Quick Drop!** First to react gets {REWARD_CENTS / 100:g} Capycoins")
            self.active[message.id] = {
                "guild_id": guild_id, "channel_id": channel_id,
                "expires": time.monotonic() + EXPIRE_MINUTES * 60}
            self.last_drop[guild_id] = time.monotonic()
            await message.add_reaction(FIRE)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if payload.message_id not in self.active:
            return
        if payload.user_id == self.bot.user.id or (payload.member and payload.member.bot):
            return
        if self.active.pop(payload.message_id, None) is None:
            return  # somebody else was a split second faster

        await self.bot.db.add_balance(payload.user_id, REWARD_CENTS)
        name = payload.member.display_name if payload.member else "Someone"
        name = discord.utils.escape_markdown(discord.utils.escape_mentions(name))
        channel = self.bot.get_channel(payload.channel_id)
        if channel:
            try:
                await channel.send(f"🔥 **{name}** won the quick drop! (+{REWARD_CENTS / 100:g} Capycoins)")
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(QuickDrop(bot))