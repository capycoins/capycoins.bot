from __future__ import annotations

import math

import discord
from discord import app_commands
from discord.ext import commands

import loot
from cooldowns import UserCooldown

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
TOP_COUNT = 10


class Leaderboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldown = UserCooldown(3)

    async def _name(self, guild: discord.Guild | None, user_id: int) -> str:
        member = guild.get_member(user_id) if guild else None
        user = member or self.bot.get_user(user_id)
        if user is None:
            try:
                user = await self.bot.fetch_user(user_id)
            except discord.HTTPException:
                return "Unknown user"
        return discord.utils.escape_markdown(user.display_name)

    async def _embed(self, guild: discord.Guild | None, user_id: int) -> discord.Embed:
        rows = await self.bot.db.top_balances(TOP_COUNT)
        lines = []
        for rank, (uid, balance) in enumerate(rows, start=1):
            name = await self._name(guild, uid)
            lines.append(f"{MEDALS.get(rank, f'**{rank}.**')} {name} · {loot.fmt_cents(balance)}")
        embed = discord.Embed(title="🏆 Capycoins Leaderboard",
                              description="\n".join(lines) or "Nobody has any capycoins yet!",
                              color=0x8B5A2B)
        rank = await self.bot.db.get_rank(user_id)
        if rank:
            embed.set_footer(text=f"Your rank: #{rank}")
        return embed

    # capy leaderboard / capy baltop / capy top  and  /leaderboard
    @commands.hybrid_command(name="leaderboard", aliases=["baltop", "top"],
                             description="See the richest capybaras")
    async def leaderboard(self, ctx: commands.Context):
        left = self.cooldown.hit(ctx.author.id)
        if left:
            await ctx.reply(f"⏳ Try again in **{math.ceil(left)}s**.")
            return
        await ctx.reply(embed=await self._embed(ctx.guild, ctx.author.id))

    async def _slash(self, interaction: discord.Interaction):
        left = self.cooldown.hit(interaction.user.id)
        if left:
            await interaction.response.send_message(
                f"⏳ Try again in **{math.ceil(left)}s**.", ephemeral=True)
            return
        await interaction.response.send_message(
            embed=await self._embed(interaction.guild, interaction.user.id))

    # /baltop and /top (slash commands can't have aliases, so they are separate commands)
    @app_commands.command(name="baltop", description="See the richest capybaras")
    async def baltop(self, interaction: discord.Interaction):
        await self._slash(interaction)

    @app_commands.command(name="top", description="See the richest capybaras")
    async def top(self, interaction: discord.Interaction):
        await self._slash(interaction)


async def setup(bot):
    await bot.add_cog(Leaderboard(bot))