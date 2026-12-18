"""Core data models and shared helpers."""
from __future__ import annotations

from dataclasses import dataclass, field

# Well-known participants and groups referenced by the lottery rules.
CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

UNRANKED_LEVEL = 99
_LEVEL_KEYWORDS = (
    ("first prize", 1),
    ("second prize", 2),
    ("third prize", 3),
)


def normalize(text: str | None) -> str:
    """Normalize a name/group for case-insensitive, whitespace-tolerant comparison."""
    if text is None:
        return ""
    return " ".join(str(text).split()).casefold()


@dataclass
class User:
    """A team building participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configuration.

    avoid_groups: departments whose members must not win this prize.
    associated_drawer: name of the lottery person who draws this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def prize_level_rank(name: str) -> int:
    """Return a numeric level for a prize name (1 = highest). Unknown levels sort last."""
    lowered = normalize(name)
    for keyword, rank in _LEVEL_KEYWORDS:
        if keyword in lowered:
            return rank
    return UNRANKED_LEVEL


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes ordered from highest to lowest level; ties keep original order."""
    return sorted(prizes, key=lambda prize: prize_level_rank(prize.name))
