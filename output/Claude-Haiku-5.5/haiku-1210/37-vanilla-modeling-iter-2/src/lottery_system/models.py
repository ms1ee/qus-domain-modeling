"""Core domain models and shared constants."""

import re
from dataclasses import dataclass
from typing import List, Optional


# Well-known names and groups referenced by the lottery rule engine.
CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
}
_UNKNOWN_LEVEL = 999


def names_equal(a: Optional[str], b: Optional[str]) -> bool:
    """Case-insensitive, whitespace-tolerant comparison of two strings."""
    if a is None or b is None:
        return False
    return a.strip().casefold() == b.strip().casefold()


def prize_level(prize_name: str) -> int:
    """Derive a prize level from its name (First=1, Second=2, Third=3, ...).

    Prizes without a recognised level keyword are ranked after all leveled prizes.
    """
    for token in re.findall(r"[a-zA-Z]+", prize_name.lower()):
        if token in _LEVEL_WORDS:
            return _LEVEL_WORDS[token]
    return _UNKNOWN_LEVEL


@dataclass(frozen=True)
class User:
    """A participant with name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize to be drawn.

    avoid_groups: department names that must not win this prize.
    associated_drawer: the lottery person for this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: Optional[List[str]] = None
    associated_drawer: Optional[str] = None

    def __post_init__(self) -> None:
        self.avoid_groups = list(self.avoid_groups) if self.avoid_groups else []
