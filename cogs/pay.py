from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import loot
from cogs.coinflip import parse_bet  # same amount parser: "5", "2.5", "all", "*"

TAX_PERCENT = 2          # paid by the SENDER, on top of the amount
MIN_PAY_CENTS = 100      # 1 capycoin
COOLDOWN_SECONDS = 3
ALL_WORDS = ("all", "max", "*")


def tax_for(amount: int) -> int:
    """2% of the amount in whole cents, rounded UP (exact for any multiple of 50¢)."""
    return -(-amount * TAX_PERCENT // 100)


def max_sendable(balance: int) -> int:
    """Largest amount the recipient can receive when the sender must also cover the tax."""
    amount = balance * 100 // (100 + TAX_PERCENT)
    while amount > 0 and amount + tax_for(amount) > balance:
        amount -= 1
    while amount + 1 + tax_for(amount + 1) <= balance:
        amount += 1
    return amount


class Pay(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="pay", description="Send capycoins to another player (+2% tax, paid by you)")
    @app_commands.describe(user="Who to pay", amount="Amount they receive, in capycoins (or 'all' / *)")
    @commands.guild_only()
    @commands.cooldown(1, COOLDOWN_SECONDS, commands.BucketType.user)
    async def pay(self, ctx: commands.Context, user: discord.Member, amount: str):
        if user.bot:
            await ctx.reply("Bots don't need capycoins! 🤖")
            return
        if user.id == ctx.author.id:
            await ctx.reply("You can't pay yourself.")
            return

        balance = await self.bot.db.get_balance(ctx.author.id)
        if amount.strip().lower() in ALL_WORDS:
            cents = max_sendable(balance)   # everything you have, minus the tax
        else:
            cents = parse_bet(amount, balance)
        if cents is None or cents <= 0:
            if amount.strip().lower() in ALL_WORDS:
                await ctx.reply("You don't have anything to send.")
            else:
                await ctx.reply("That isn't a valid amount. Try `capy pay @user 5`, `capy pay @user 2.5` or `capy pay @user *`.")
            return
        if cents < MIN_PAY_CENTS:
            await ctx.reply(f"The minimum payment is **{loot.fmt_cents(MIN_PAY_CENTS)}** (before tax).")
            return

        tax = tax_for(cents)
        total = cents + tax
        if total > balance:
            await ctx.reply(
                f"Sending **{loot.fmt_cents(cents)}** costs **{loot.fmt_cents(total)}** with the "
                f"{TAX_PERCENT}% tax, but you only have **{loot.fmt_cents(balance)}**.")
            return

        new_balance = await self.bot.db.transfer(ctx.author.id, user.id, total, cents)
        if new_balance is None:  # balance dropped between the check and the payment
            await ctx.reply("You can't afford that payment anymore.")
            return

        await ctx.reply(
            f"💸 You paid {user.mention} **{loot.fmt_cents(cents)}**. "
            f"Tax ({TAX_PERCENT}%): {loot.fmt_cents(tax)}, so **{loot.fmt_cents(total)}** was taken from you.\n"
            f"Your balance: {loot.fmt_cents(new_balance)}")


async def setup(bot):
    await bot.add_cog(Pay(bot))