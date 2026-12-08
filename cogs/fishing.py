from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import loot

FISH_COOLDOWN = 10  # seconds per user


class Fishing(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="fish", aliases=["f"], description="Cast your line and see what you catch")
    @commands.cooldown(1, FISH_COOLDOWN, commands.BucketType.user)
    async def fish(self, ctx: commands.Context):
        item = loot.roll()
        await self.bot.db.add_item(ctx.author.id, item.key)
        flair = " 🌟 **Rare catch!**" if item.tier == "High value" else ""
        await ctx.reply(
            f"🎣 You caught {item.emoji} **{item.name}** "
            f"(worth {loot.fmt_cents(item.value)})!{flair}")

    @commands.hybrid_command(name="inventory", aliases=["inv", "inven"],
                             description="Check your lootbag")
    async def inventory(self, ctx: commands.Context):
        inv = await self.bot.db.get_inventory(ctx.author.id)
        if not inv:
            await ctx.reply("🎒 Your lootbag is empty. Try `capy fish`!")
            return
        lines, total = [], 0
        for item in loot.ITEMS:  # keeps lowest -> highest order
            qty = inv.get(item.key, 0)
            if qty:
                total += qty * item.value
                lines.append(f"{item.emoji} **{item.name}** ×{qty} · {loot.fmt_cents(item.value)} each")
        embed = discord.Embed(title=f"🎒 {ctx.author.display_name}'s lootbag",
                              description="\n".join(lines), color=0x8B5A2B)
        embed.set_footer(text=f"Total value: {loot.fmt_cents(total)}")
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="sell", description="Sell loot for capycoins (use * for everything)")
    @app_commands.describe(item="Item name, or * to sell everything")
    async def sell(self, ctx: commands.Context, *, item: str):
        query = item.strip()
        if query in ("*", "all"):
            count, total = await self.bot.db.sell(ctx.author.id, loot.VALUES)
            if not count:
                await ctx.reply("🎒 Your lootbag is empty. Nothing to sell!")
                return
            await ctx.reply(f"💰 Sold **{count}** item(s) for **{loot.fmt_cents(total)}**!")
            return

        found = loot.find_item(query)
        if found is None:
            await ctx.reply(f"❓ I don't know an item called `{discord.utils.escape_markdown(query)}`.")
            return
        count, total = await self.bot.db.sell(ctx.author.id, loot.VALUES, only_key=found.key)
        if not count:
            await ctx.reply(f"You don't have any {found.emoji} **{found.name}**.")
            return
        await ctx.reply(f"💰 Sold {found.emoji} **{found.name}** ×{count} for **{loot.fmt_cents(total)}**!")

    @sell.autocomplete("item")
    async def sell_autocomplete(self, interaction: discord.Interaction, current: str):
        inv = await self.bot.db.get_inventory(interaction.user.id)
        options = [("* (sell everything)", "*")] if inv else []
        options += [(f"{loot.BY_KEY[k].name} (×{q})", loot.BY_KEY[k].name)
                    for k, q in inv.items() if k in loot.BY_KEY]
        cur = current.lower()
        return [app_commands.Choice(name=n, value=v) for n, v in options if cur in n.lower()][:25]

    @commands.hybrid_command(name="balance", aliases=["bal"], description="Check your capycoin balance")
    async def balance(self, ctx: commands.Context):
        bal = await self.bot.db.get_balance(ctx.author.id)
        await ctx.reply(f"🪙 You have **{loot.fmt_cents(bal)}**.")


async def setup(bot):
    await bot.add_cog(Fishing(bot))