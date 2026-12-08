from __future__ import annotations

import random
from decimal import Decimal, InvalidOperation

import discord
from discord import app_commands
from discord.ext import commands

import loot

COOLDOWN_SECONDS = 5
MIN_BET_CENTS = 5  # 5¢

SIDES = {"heads": "heads", "head": "heads", "h": "heads",
         "tails": "tails", "tail": "tails", "t": "tails"}


def parse_bet(text: str, balance: int) -> int | None:
    """'2.5' -> 250 cents, 'all' or '*' -> whole balance. None if it isn't a valid amount."""
    text = text.strip().lower()
    if text in ("all", "max", "*"):
        return balance
    try:
        cents = Decimal(text) * 100
    except InvalidOperation:
        return None
    if not cents.is_finite() or cents <= 0 or cents != cents.to_integral_value():
        return None  # e.g. negative, zero, or more than 2 decimal places
    return int(cents)


class Coinflip(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="cf", aliases=["coinflip"],
                             description="Bet capycoins on a coin flip")
    @app_commands.describe(bet="Amount in capycoins (or 'all' / *)", side="Heads or tails")
    @app_commands.choices(side=[app_commands.Choice(name="Heads", value="heads"),
                                app_commands.Choice(name="Tails", value="tails")])
    @commands.cooldown(1, COOLDOWN_SECONDS, commands.BucketType.user)
    async def cf(self, ctx: commands.Context, bet: str, side: str):
        # let people type either "capy cf 5 heads" or "capy cf heads 5"
        if bet.lower() in SIDES and side.lower() not in SIDES:
            bet, side = side, bet
        choice = SIDES.get(side.lower())
        if choice is None:
            await ctx.reply("Pick **heads** or **tails**. Example: `capy cf 5 heads`")
            return

        balance = await self.bot.db.get_balance(ctx.author.id)
        amount = parse_bet(bet, balance)
        if amount is None or amount <= 0:
            await ctx.reply("That isn't a valid bet. Try something like `capy cf 5 heads` or `capy cf all tails`.")
            return
        if amount < MIN_BET_CENTS:
            await ctx.reply(f"The minimum bet is **{loot.fmt_cents(MIN_BET_CENTS)}**.")
            return
        if amount > balance:
            await ctx.reply(f"You only have **{loot.fmt_cents(balance)}**.")
            return

        result = random.choice(("heads", "tails"))
        won = result == choice
        new_balance = await self.bot.db.flip_bet(ctx.author.id, amount, won)
        if new_balance is None:  # balance dropped between the check and the bet
            await ctx.reply("You can't afford that bet anymore.")
            return

        if won:
            await ctx.reply(f"🪙 It landed on **{result}**! You won **{loot.fmt_cents(amount)}**. "
                            f"Balance: {loot.fmt_cents(new_balance)}")
        else:
            await ctx.reply(f"🪙 It landed on **{result}**. You lost **{loot.fmt_cents(amount)}**. "
                            f"Balance: {loot.fmt_cents(new_balance)}")


async def setup(bot):
    await bot.add_cog(Coinflip(bot))