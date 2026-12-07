from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import loot
from cogs.coinflip import parse_bet  # same amount parser: "5", "2.5", "all"

TAX_PERCENT = 2        # the recipient receives this much less than the sender pays
MIN_PAY_CENTS = 10     # 10¢


def tax_for(amount: int) -> int:
    """2% of the amount, rounded UP so tiny payments can't dodge the tax."""
    return -(-amount * TAX_PERCENT // 100)


class Pay(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="pay", description="Send capycoins to another player (2% tax)")
    @app_commands.describe(user="Who to pay", amount="Amount in capycoins (or 'all')")
    @commands.guild_only()
    async def pay(self, ctx: commands.Context, user: discord.Member, amount: str):
        if user.bot:
            await ctx.reply("Bots don't need capycoins! 🤖")
            return
        if user.id == ctx.author.id:
            await ctx.reply("You can't pay yourself.")
            return

        balance = await self.bot.db.get_balance(ctx.author.id)
        cents = parse_bet(amount, balance)
        if cents is None or cents <= 0:
            await ctx.reply("That isn't a valid amount. Try `capy pay @user 5` or `capy pay @user 2.5`.")
            return
        if cents < MIN_PAY_CENTS:
            await ctx.reply(f"The minimum payment is **{loot.fmt_cents(MIN_PAY_CENTS)}**.")
            return
        if cents > balance:
            await ctx.reply(f"You only have **{loot.fmt_cents(balance)}**.")
            return

        tax = tax_for(cents)
        received = cents - tax
        new_balance = await self.bot.db.transfer(ctx.author.id, user.id, cents, received)
        if new_balance is None:  # balance dropped between the check and the payment
            await ctx.reply("You can't afford that payment anymore.")
            return

        await ctx.reply(
            f"💸 You paid {user.mention} **{loot.fmt_cents(cents)}**. "
            f"They received **{loot.fmt_cents(received)}** ({TAX_PERCENT}% tax: {loot.fmt_cents(tax)}).\n"
            f"Your balance: {loot.fmt_cents(new_balance)}")


async def setup(bot):
    await bot.add_cog(Pay(bot))