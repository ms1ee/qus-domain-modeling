"""Core data models and shared helpers for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Special lottery persons and groups referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"

_RANK_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
_LOWEST_RANK = 999


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize with its quantity, avoidance groups and associated lottery person."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def normalize(text: str) -> str:
    """Normalize a string for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(text.split()).casefold()


def is_same(a: str, b: str) -> bool:
    """Return True if two strings refer to the same name/group."""
    return normalize(a) == normalize(b)


def drawer_is(prize: Prize, drawer_name: str) -> bool:
    """Return True if the prize's associated lottery person matches the given name."""
    return prize.associated_drawer is not None and is_same(prize.associated_drawer, drawer_name)


def is_cheng_ru(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return is_same(user.department, CHENG_RU_GROUP)


def prize_rank(name: str) -> int:
    """Return the level of a prize from its name (1 = highest). Unknown levels rank last."""
    for token in re.findall(r"[a-z]+", name.lower()):
        if token in _RANK_WORDS:
            return _RANK_WORDS[token]
    return _LOWEST_RANK
