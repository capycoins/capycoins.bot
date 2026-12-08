from __future__ import annotations

import random
import time

from discord.ext import commands

import loot

BASE_CENTS = 500             # 5 capycoins
STREAK_STEP_CENTS = 50       # +0.50 capycoins for every day of streak
RANDOM_MIN, RANDOM_MAX = 25, 75
RESET_UTC_OFFSET_HOURS = 0   # dailies reset at midnight UTC; shift this to move the reset time


def day_index() -> int:
    return int((time.time() + RESET_UTC_OFFSET_HOURS * 3600) // 86400)


def next_reset_unix(today: int) -> int:
    return (today + 1) * 86400 - RESET_UTC_OFFSET_HOURS * 3600


class Daily(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="daily", description="Claim your daily capycoins")
    async def daily(self, ctx: commands.Context):
        today = day_index()
        result = await self.bot.db.claim_daily(
            ctx.author.id, today, BASE_CENTS, STREAK_STEP_CENTS,
            random.randint(RANDOM_MIN, RANDOM_MAX))

        if not result["claimed"]:
            ts = next_reset_unix(today)
            await ctx.reply(f"🌙 You already claimed your daily today! Come back <t:{ts}:R> "
                            f"(streak: **{result['streak']}** day(s)).")
            return

        parts = [f"{loot.fmt_cents(BASE_CENTS)} base"]
        if result["streak_bonus"]:
            parts.append(f"{loot.fmt_cents(result['streak_bonus'])} streak bonus")
        parts.append(f"{loot.fmt_cents(result['lucky'])} lucky bonus")
        msg = (f"🌅 **Daily reward!** You received **{loot.fmt_cents(result['reward'])}**.\n"
               f"🔥 Streak: **{result['streak']}** day(s) ({' + '.join(parts)})")
        if result["lost_streak"] > 0:
            msg += f"\n💔 You missed a day, so your {result['lost_streak']}-day streak was reset."
        await ctx.reply(msg)


async def setup(bot):
    await bot.add_cog(Daily(bot))