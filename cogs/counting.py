from __future__ import annotations

import discord
from discord.ext import commands

import mathparse

LIME = "\U0001F34B\u200D\U0001F7E9"   # 🍋‍🟩
REWARD_CENTS = 250                    # 2.5 capycoins for a correct number
PENALTY_CENTS = 1000                  # 10 capycoins for a wrong number
MAX_NUMBER = 2 ** 62                  # keeps numbers inside the database's range


class Counting(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self) -> None:
        # remember counting channels in memory so normal chat never hits the database
        self.bot.counting_channels = set(await self.bot.db.get_counting_channels())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if message.channel.id not in self.bot.counting_channels:
            return

        text = message.content.strip()
        if not mathparse.is_candidate(text):
            return  # has text in it (or isn't a number at all): ignore
        try:
            value = mathparse.evaluate(text)
        except mathparse.MathError:
            return  # not a valid expression: ignore

        number = int(value) if value.denominator == 1 and 0 <= value < MAX_NUMBER else None
        result = await self.bot.db.count_attempt(
            message.guild.id, message.channel.id, message.author.id,
            number, REWARD_CENTS, PENALTY_CENTS)

        try:
            if result == "correct":
                try:
                    await message.add_reaction(LIME)
                except discord.HTTPException:
                    await message.add_reaction("🍋")  # fallback if the lime emoji isn't available
            else:
                await message.add_reaction("❌")
                if result == "repeat":
                    await message.reply("You can't count two in a row! Let someone else go next.",
                                        mention_author=False)
        except discord.HTTPException:
            pass  # missing permission or the message was deleted


async def setup(bot):
    await bot.add_cog(Counting(bot))