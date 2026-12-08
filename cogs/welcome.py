from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands


class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    setup = app_commands.Group(
        name="setup",
        description="Configure the Capycoins bot",
        default_permissions=discord.Permissions(manage_guild=True),
        guild_only=True,
    )

    @setup.command(name="join", description="Announce members joining/leaving in a channel")
    @app_commands.describe(channel="Channel for join/leave messages")
    async def setup_join(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "This command can only be used in a server.", ephemeral=True)
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "I couldn't verify my permissions in this server.", ephemeral=True)
            return
        perms = channel.permissions_for(bot_member)
        if not (perms.view_channel and perms.send_messages):
            await interaction.response.send_message(
                f"❌ I can't send messages in {channel.mention}. Please give me access first.",
                ephemeral=True)
            return
        added = await self.bot.db.add_join_channel(interaction.guild_id, channel.id)
        msg = (f"✅ I'll announce joins and leaves in {channel.mention}." if added
               else f"{channel.mention} is already set up.")
        await interaction.response.send_message(msg)

    @setup.command(name="remove", description="Stop announcing joins/leaves in a channel")
    @app_commands.describe(channel="Channel to remove")
    async def setup_remove(self, interaction: discord.Interaction, channel: discord.TextChannel):
        removed = await self.bot.db.remove_join_channel(interaction.guild_id, channel.id)
        await interaction.response.send_message(
            f"✅ Removed {channel.mention}." if removed else f"{channel.mention} wasn't set up.")

    @setup.command(name="list", description="Show channels used for join/leave messages")
    async def setup_list(self, interaction: discord.Interaction):
        ids = await self.bot.db.get_join_channels(interaction.guild_id)
        text = "\n".join(f"<#{i}>" for i in ids) or "No channels configured. Use `/setup join`."
        await interaction.response.send_message(text, ephemeral=True)

    @setup.command(name="counting", description="Set the counting channel")
    @app_commands.describe(channel="Channel where people count")
    async def setup_counting(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "This command can only be used in a server.", ephemeral=True)
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "I couldn't verify my permissions in this server.", ephemeral=True)
            return
        perms = channel.permissions_for(bot_member)
        if not (perms.view_channel and perms.read_message_history and perms.add_reactions):
            await interaction.response.send_message(
                f"❌ I need **View Channel**, **Read Message History** and **Add Reactions** "
                f"in {channel.mention} first.", ephemeral=True)
            return
        old, number = await self.bot.db.set_counting_channel(interaction.guild_id, channel.id)
        if old:
            self.bot.counting_channels.discard(old)
        self.bot.counting_channels.add(channel.id)
        await interaction.response.send_message(
            f"✅ {channel.mention} is now the counting channel. The next number is **{number + 1}**.")

    @setup.command(name="quickdrop", description="Set the channel for random Quick Drops")
    @app_commands.describe(channel="Channel where Quick Drops appear")
    async def setup_quickdrop(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "This command can only be used in a server.", ephemeral=True)
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "I couldn't verify my permissions in this server.", ephemeral=True)
            return
        perms = channel.permissions_for(bot_member)
        if not (perms.view_channel and perms.send_messages and perms.add_reactions):
            await interaction.response.send_message(
                f"❌ I need **View Channel**, **Send Messages** and **Add Reactions** "
                f"in {channel.mention} first.", ephemeral=True)
            return
        await self.bot.db.set_quickdrop_channel(interaction.guild_id, channel.id)
        await interaction.response.send_message(
            f"✅ Quick Drops will now appear in {channel.mention} every so often "
            f"while enough people are online.")

    async def _announce(self, guild: discord.Guild, text: str) -> None:
        for channel_id in await self.bot.db.get_join_channels(guild.id):
            channel = guild.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel):
                continue
            try:  # plain text, not an embed
                await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await self._announce(member.guild, f"Welcome {member.mention} to Capycoins Discord!")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        name = discord.utils.escape_markdown(discord.utils.escape_mentions(member.display_name))
        await self._announce(member.guild, f"Goodbye **{name}**, we'll miss you!")


async def setup(bot):
    await bot.add_cog(Welcome(bot))