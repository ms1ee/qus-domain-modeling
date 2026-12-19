"""Core data models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Valid associated lottery persons (drawers).
DRAWERS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

_LEVEL_KEYWORDS = (
    ("special", 0),
    ("first", 1),
    ("second", 2),
    ("third", 3),
    ("fourth", 4),
    ("fifth", 5),
)
_UNKNOWN_LEVEL_RANK = 100


@dataclass(frozen=True)
class User:
    """A lottery participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level_rank(name: str) -> int:
    """Return a numeric rank for a prize level (lower value means higher level).

    Prize names starting with a level keyword ("Special", "First", "Second", ...)
    are ranked accordingly. Unknown levels are ranked last, keeping their
    relative order (sorting is stable).
    """
    lowered = (name or "").strip().lower()
    for keyword, rank in _LEVEL_KEYWORDS:
        if lowered.startswith(keyword):
            return rank
    return _UNKNOWN_LEVEL_RANK


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes sorted from highest to lowest level, stable within a level."""
    return sorted(prizes, key=lambda prize: prize_level_rank(prize.name))
