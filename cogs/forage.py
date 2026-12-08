from __future__ import annotations

import math

import discord
from discord import app_commands
from discord.ext import commands

import loot
from cooldowns import UserCooldown

COOLDOWN_SECONDS = 10


class Forage(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldown = UserCooldown(COOLDOWN_SECONDS)

    async def _forage(self, user_id: int) -> str:
        left = self.cooldown.hit(user_id)
        if left:
            return f"⏳ You're still catching your breath! Try again in **{math.ceil(left)}s**."
        item = loot.roll(loot.FORAGE_ITEMS)
        await self.bot.db.add_item(user_id, item.key)
        flair = " 🌟 **Rare find!**" if item.tier == "High value" else ""
        return (f"🧺 You wandered through the woods and found {item.emoji} **{item.name}** "
                f"(worth {loot.fmt_cents(item.value)})!{flair}")

    # capy forage / capy hunt / capy h  and  /forage
    @commands.hybrid_command(name="forage", aliases=["hunt", "h"],
                             description="Search the woods for goodies")
    async def forage(self, ctx: commands.Context):
        await ctx.reply(await self._forage(ctx.author.id))

    # /hunt (slash commands can't have aliases, so it's its own command)
    @app_commands.command(name="hunt", description="Search the woods for goodies")
    async def hunt(self, interaction: discord.Interaction):
        await interaction.response.send_message(await self._forage(interaction.user.id))


async def setup(bot):
    await bot.add_cog(Forage(bot))