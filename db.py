"""Supabase (Postgres) storage for the Capycoins bot.

Same public methods as the SQLite version, so the cogs don't change.
Connects straight to Postgres with asyncpg so selling can run in one transaction.
"""
from __future__ import annotations

import os

import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_join_channels (
    guild_id   BIGINT NOT NULL,
    channel_id BIGINT NOT NULL,
    PRIMARY KEY (guild_id, channel_id)
);
CREATE TABLE IF NOT EXISTS bot_users (
    discord_id    BIGINT PRIMARY KEY,
    balance_cents BIGINT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bot_inventory (
    discord_id BIGINT NOT NULL,
    item_key   TEXT   NOT NULL,
    quantity   INTEGER NOT NULL,
    PRIMARY KEY (discord_id, item_key)
);
CREATE TABLE IF NOT EXISTS bot_counting (
    guild_id       BIGINT PRIMARY KEY,
    channel_id     BIGINT NOT NULL,
    current_number BIGINT NOT NULL DEFAULT 0
);
ALTER TABLE bot_counting ADD COLUMN IF NOT EXISTS last_user_id BIGINT;
CREATE TABLE IF NOT EXISTS bot_daily (
    discord_id     BIGINT PRIMARY KEY,
    last_claim_day BIGINT NOT NULL DEFAULT -1,
    streak         INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bot_quickdrop (
    guild_id   BIGINT PRIMARY KEY,
    channel_id BIGINT NOT NULL
);
-- Block the public Supabase REST API from these tables (the bot connects as
-- the database owner, which bypasses RLS).
ALTER TABLE bot_join_channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_users         ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_inventory     ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_counting      ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_daily         ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_quickdrop     ENABLE ROW LEVEL SECURITY;
"""


def _affected(status: str) -> bool:
    """asyncpg returns e.g. 'INSERT 0 1' / 'DELETE 0'; True if any row changed."""
    return status.split()[-1] != "0"


class Database:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ["DATABASE_URL"]
        self.pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        # statement_cache_size=0 keeps this working with Supabase's transaction pooler too
        pool = await asyncpg.create_pool(
            self.dsn, min_size=1, max_size=5, statement_cache_size=0)
        self.pool = pool
        await pool.execute(SCHEMA)

    def _get_pool(self) -> asyncpg.Pool:
        pool = self.pool
        if pool is None:
            raise RuntimeError("Database is not connected.")
        return pool

    async def close(self) -> None:
        pool = self.pool
        if pool is not None:
            await pool.close()

    # ---- join/leave channels ----
    async def add_join_channel(self, guild_id: int, channel_id: int) -> bool:
        status = await self._get_pool().execute(
            "INSERT INTO bot_join_channels (guild_id, channel_id) VALUES ($1, $2) "
            "ON CONFLICT DO NOTHING", guild_id, channel_id)
        return _affected(status)

    async def remove_join_channel(self, guild_id: int, channel_id: int) -> bool:
        status = await self._get_pool().execute(
            "DELETE FROM bot_join_channels WHERE guild_id = $1 AND channel_id = $2",
            guild_id, channel_id)
        return _affected(status)

    async def get_join_channels(self, guild_id: int) -> list[int]:
        rows = await self._get_pool().fetch(
            "SELECT channel_id FROM bot_join_channels WHERE guild_id = $1", guild_id)
        return [r["channel_id"] for r in rows]

    # ---- economy / inventory ----
    async def add_item(self, user_id: int, item_key: str, qty: int = 1) -> None:
        await self._get_pool().execute(
            "INSERT INTO bot_inventory (discord_id, item_key, quantity) VALUES ($1, $2, $3) "
            "ON CONFLICT (discord_id, item_key) "
            "DO UPDATE SET quantity = bot_inventory.quantity + EXCLUDED.quantity",
            user_id, item_key, qty)

    async def get_inventory(self, user_id: int) -> dict[str, int]:
        rows = await self._get_pool().fetch(
            "SELECT item_key, quantity FROM bot_inventory "
            "WHERE discord_id = $1 AND quantity > 0", user_id)
        return {r["item_key"]: r["quantity"] for r in rows}

    async def get_balance(self, user_id: int) -> int:
        bal = await self._get_pool().fetchval(
            "SELECT balance_cents FROM bot_users WHERE discord_id = $1", user_id)
        return bal or 0

    async def sell(self, user_id: int, values: dict[str, int],
                   only_key: str | None = None) -> tuple[int, int]:
        """Sell one item type (only_key) or everything. Returns (items_sold, cents_earned)."""
        async with self._get_pool().acquire() as conn, conn.transaction():
            # DELETE ... RETURNING is atomic, so two simultaneous sells can't double-pay.
            if only_key:
                rows = await conn.fetch(
                    "DELETE FROM bot_inventory WHERE discord_id = $1 AND item_key = $2 "
                    "RETURNING item_key, quantity", user_id, only_key)
            else:
                rows = await conn.fetch(
                    "DELETE FROM bot_inventory WHERE discord_id = $1 "
                    "RETURNING item_key, quantity", user_id)
            count = sum(r["quantity"] for r in rows)
            total = sum(r["quantity"] * values[r["item_key"]]
                        for r in rows if r["item_key"] in values)
            if count:
                await conn.execute(
                    "INSERT INTO bot_users (discord_id, balance_cents) VALUES ($1, $2) "
                    "ON CONFLICT (discord_id) "
                    "DO UPDATE SET balance_cents = bot_users.balance_cents + EXCLUDED.balance_cents",
                    user_id, total)
            return count, total

    # ---- coinflip ----
    async def flip_bet(self, user_id: int, bet: int, won: bool) -> int | None:
        """Apply a coinflip result. Returns the new balance, or None if the user can't afford the bet."""
        delta = bet if won else -bet
        return await self._get_pool().fetchval(
            "UPDATE bot_users SET balance_cents = balance_cents + $2::bigint "
            "WHERE discord_id = $1 AND balance_cents >= $3::bigint "
            "RETURNING balance_cents", user_id, delta, bet)

    # ---- counting ----
    async def set_counting_channel(self, guild_id: int, channel_id: int) -> tuple[int | None, int]:
        """Set the counting channel. Returns (previous_channel_id, current_number)."""
        async with self._get_pool().acquire() as conn, conn.transaction():
            old = await conn.fetchval(
                "SELECT channel_id FROM bot_counting WHERE guild_id = $1", guild_id)
            number = await conn.fetchval(
                "INSERT INTO bot_counting (guild_id, channel_id) VALUES ($1, $2) "
                "ON CONFLICT (guild_id) DO UPDATE SET channel_id = EXCLUDED.channel_id, "
                "current_number = CASE WHEN bot_counting.channel_id = EXCLUDED.channel_id "
                "THEN bot_counting.current_number ELSE 0 END, "
                "last_user_id = CASE WHEN bot_counting.channel_id = EXCLUDED.channel_id "
                "THEN bot_counting.last_user_id ELSE NULL END "
                "RETURNING current_number", guild_id, channel_id)
            return old, number

    async def get_counting_channels(self) -> list[int]:
        rows = await self._get_pool().fetch("SELECT channel_id FROM bot_counting")
        return [r["channel_id"] for r in rows]

    async def count_attempt(self, guild_id: int, channel_id: int, user_id: int,
                            number: int | None, reward: int, penalty: int) -> str:
        """Handle one number sent in a counting channel.

        Returns "correct", "repeat" (same person counted twice in a row) or "wrong".
        The row is locked (FOR UPDATE) so two simultaneous messages are handled one at a time.
        """
        async with self._get_pool().acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                "SELECT current_number, last_user_id FROM bot_counting "
                "WHERE guild_id = $1 AND channel_id = $2 FOR UPDATE", guild_id, channel_id)
            if row is None:
                return "wrong"

            if row["last_user_id"] == user_id:
                result = "repeat"
            elif number is not None and number == row["current_number"] + 1:
                result = "correct"
            else:
                result = "wrong"

            if result == "correct":
                await conn.execute(
                    "UPDATE bot_counting SET current_number = $3::bigint, last_user_id = $4 "
                    "WHERE guild_id = $1 AND channel_id = $2", guild_id, channel_id, number, user_id)
                await conn.execute(
                    "INSERT INTO bot_users (discord_id, balance_cents) VALUES ($1, $2::bigint) "
                    "ON CONFLICT (discord_id) "
                    "DO UPDATE SET balance_cents = bot_users.balance_cents + EXCLUDED.balance_cents",
                    user_id, reward)
            else:  # penalty can't push a balance below 0
                await conn.execute(
                    "INSERT INTO bot_users (discord_id, balance_cents) VALUES ($1, 0) "
                    "ON CONFLICT (discord_id) "
                    "DO UPDATE SET balance_cents = GREATEST(bot_users.balance_cents - $2::bigint, 0)",
                    user_id, penalty)
            return result

    # ---- payments ----
    async def transfer(self, sender_id: int, recipient_id: int, amount: int, received: int) -> int | None:
        """Move money between players. The sender loses `amount`, the recipient gains `received`
        (the difference is the tax and simply disappears). Returns the sender's new balance,
        or None if the sender can't afford it."""
        async with self._get_pool().acquire() as conn, conn.transaction():
            # make sure both rows exist, then lock them in a fixed order (avoids deadlocks)
            for uid in (sender_id, recipient_id):
                await conn.execute(
                    "INSERT INTO bot_users (discord_id) VALUES ($1) ON CONFLICT DO NOTHING", uid)
            await conn.fetch(
                "SELECT discord_id FROM bot_users WHERE discord_id = ANY($1::bigint[]) "
                "ORDER BY discord_id FOR UPDATE", [sender_id, recipient_id])
            new_balance = await conn.fetchval(
                "UPDATE bot_users SET balance_cents = balance_cents - $2::bigint "
                "WHERE discord_id = $1 AND balance_cents >= $2::bigint "
                "RETURNING balance_cents", sender_id, amount)
            if new_balance is None:
                return None
            await conn.execute(
                "UPDATE bot_users SET balance_cents = balance_cents + $2::bigint "
                "WHERE discord_id = $1", recipient_id, received)
            return new_balance

    # ---- daily ----
    async def claim_daily(self, user_id: int, today: int, base: int, step: int, lucky: int) -> dict:
        """Claim the daily reward. `today` is a day number; streak is kept as a simple counter
        (no per-day history is stored)."""
        async with self._get_pool().acquire() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO bot_daily (discord_id) VALUES ($1) ON CONFLICT DO NOTHING", user_id)
            row = await conn.fetchrow(
                "SELECT last_claim_day, streak FROM bot_daily WHERE discord_id = $1 FOR UPDATE",
                user_id)
            last, streak = row["last_claim_day"], row["streak"]
            if last >= today:
                return {"claimed": False, "streak": streak}

            if last == today - 1:
                new_streak, lost = streak + 1, 0
            else:  # first claim ever, or a missed day
                new_streak, lost = 1, streak
            streak_bonus = (new_streak - 1) * step
            reward = base + streak_bonus + lucky

            await conn.execute(
                "UPDATE bot_daily SET last_claim_day = $2::bigint, streak = $3::int WHERE discord_id = $1",
                user_id, today, new_streak)
            await conn.execute(
                "INSERT INTO bot_users (discord_id, balance_cents) VALUES ($1, $2::bigint) "
                "ON CONFLICT (discord_id) "
                "DO UPDATE SET balance_cents = bot_users.balance_cents + EXCLUDED.balance_cents",
                user_id, reward)
            return {"claimed": True, "streak": new_streak, "lost_streak": lost,
                    "reward": reward, "streak_bonus": streak_bonus, "lucky": lucky}

    # ---- leaderboard ----
    async def top_balances(self, limit: int = 10) -> list[tuple[int, int]]:
        rows = await self._get_pool().fetch(
            "SELECT discord_id, balance_cents FROM bot_users WHERE balance_cents > 0 "
            "ORDER BY balance_cents DESC, discord_id LIMIT $1", limit)
        return [(r["discord_id"], r["balance_cents"]) for r in rows]

    async def get_rank(self, user_id: int) -> int | None:
        """1 = richest. None if the player has no capycoins."""
        balance = await self.get_balance(user_id)
        if balance <= 0:
            return None
        return await self._get_pool().fetchval(
            "SELECT COUNT(*) + 1 FROM bot_users WHERE balance_cents > $1::bigint", balance)

    # ---- quick drops ----
    async def add_balance(self, user_id: int, cents: int) -> None:
        await self._get_pool().execute(
            "INSERT INTO bot_users (discord_id, balance_cents) VALUES ($1, $2::bigint) "
            "ON CONFLICT (discord_id) "
            "DO UPDATE SET balance_cents = bot_users.balance_cents + EXCLUDED.balance_cents",
            user_id, cents)

    async def set_quickdrop_channel(self, guild_id: int, channel_id: int) -> None:
        await self._get_pool().execute(
            "INSERT INTO bot_quickdrop (guild_id, channel_id) VALUES ($1, $2) "
            "ON CONFLICT (guild_id) DO UPDATE SET channel_id = EXCLUDED.channel_id",
            guild_id, channel_id)

    async def get_quickdrop_channels(self) -> list[tuple[int, int]]:
        rows = await self._get_pool().fetch("SELECT guild_id, channel_id FROM bot_quickdrop")
        return [(r["guild_id"], r["channel_id"]) for r in rows]