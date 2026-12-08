"""Loot tables for fishing and foraging. Values are stored in cents (100 cents = 1 capycoin)."""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    key: str
    name: str
    emoji: str
    value: int      # in cents
    weight: float   # catch chance, in percent
    tier: str


def _t(tier: str, rows: list[tuple[str, str, int, float]]) -> list[Item]:
    return [Item(n.lower().replace(" ", "_"), n, e, v, w, tier) for n, e, v, w in rows]


FISH_ITEMS: list[Item] = (
    _t("Lowest value", [
        ("Leaf", "🍃", 5, 4.9),
        ("Bronze coin", "🥉", 10, 4.9),
        ("Silver coin", "🥈", 15, 4.9),
        ("Gold coin", "🥇", 20, 4.9),
    ])
    + _t("Low value", [
        ("Sparkly coin", "✨", 50, 8.1),
        ("Rock", "🪨", 75, 8.1),
        ("Orange", "🍊", 100, 8.1),
        ("Empty flower pot", "🪴", 150, 8.1),
        ("Lily pad", "🪷", 200, 8.1),
        ("Small log", "🪵", 300, 8.1),
    ])
    + _t("Medium value", [
        ("Fish bone", "🦴", 350, 9.8),
        ("Clamshell", "🐚", 400, 9.8),
        ("Crystal", "🔮", 425, 9.8),
    ])
    + _t("High value", [
        ("Pearl", "🦪", 500, 0.9),
        ("Jewel", "💎", 500, 0.9),
        ("Shark tooth", "🦷", 1000, 0.6),
    ])
)

# Same tiers and chances as fishing.
FORAGE_ITEMS: list[Item] = (
    _t("Lowest value", [
        ("Grass", "🌾", 5, 4.9),
        ("Vine", "🌿", 10, 4.9),
        ("Dandelion", "🌼", 15, 4.9),
        ("Clover", "☘️", 20, 4.9),
    ])
    + _t("Low value", [
        ("Berry", "🫐", 50, 8.1),
        ("Acorn", "🌰", 75, 8.1),
        ("Apple", "🍎", 100, 8.1),
        ("Beetle", "🪲", 150, 8.1),
        ("Feather", "🪶", 200, 8.1),
        ("Mushroom", "🍄", 300, 8.1),
    ])
    + _t("Medium value", [
        ("Bird egg", "🥚", 350, 9.8),
        ("Honeycomb", "🍯", 400, 9.8),
        ("Four-leaf clover", "🍀", 425, 9.8),
    ])
    + _t("High value", [
        ("Watermelon", "🍉", 500, 0.9),
        ("Blue butterfly", "🦋", 500, 0.9),
        ("Ancient Relic", "🏺", 1000, 0.6),
    ])
)

ITEMS: list[Item] = FISH_ITEMS + FORAGE_ITEMS   # everything that can be in a lootbag
BY_KEY: dict[str, Item] = {i.key: i for i in ITEMS}
VALUES: dict[str, int] = {i.key: i.value for i in ITEMS}


def roll(table: list[Item] | None = None) -> Item:
    table = table or FISH_ITEMS
    return random.choices(table, weights=[i.weight for i in table], k=1)[0]


def find_item(query: str) -> Item | None:
    """Match by name/key (case-insensitive); falls back to a unique partial match."""
    q = query.strip().lower().replace("_", " ").replace("-", " ")
    if not q:
        return None
    for item in ITEMS:
        if q == item.name.lower():
            return item
    partial = [i for i in ITEMS if i.name.lower().startswith(q) or q in i.name.lower()]
    return partial[0] if len(partial) == 1 else None


def fmt_cents(cents: int) -> str:
    """5 -> '5¢', 100 -> '1.00 capycoin', 150 -> '1.50 capycoins'."""
    if cents < 100:
        return f"{cents}¢"
    unit = "capycoin" if cents == 100 else "capycoins"
    return f"{cents / 100:.2f} {unit}"