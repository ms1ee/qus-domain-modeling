"""Domain models for the team building lottery system."""
from __future__ import annotations

import re
from dataclasses import dataclass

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
_UNRANKED_LEVEL = 99


def normalize_group_name(name: str) -> str:
    """Normalize a department group name for comparison (case and extra spaces ignored)."""
    return " ".join(str(name).split()).casefold()


def is_cheng_ru_group(department: str) -> bool:
    """True if the department is the Cheng Ru group (e.g. 'Cheng Ru group' or 'Cheng Ru Group')."""
    return normalize_group_name(department) == normalize_group_name(CHENG_RU_GROUP)


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize with its quantity and lottery rules.

    avoid_groups: department groups whose members are drawn only after other members.
    associated_drawer: the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] | None = None
    associated_drawer: str | None = None

    def __post_init__(self) -> None:
        self.avoid_groups = list(self.avoid_groups or [])


def prize_level(prize_name: str) -> int:
    """Return the rank of a prize from its name: First=1, Second=2, Third=3, ...

    Prizes without a recognised level word rank lowest (after all ranked prizes).
    """
    lowered = prize_name.lower()
    for word, level in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return level
    return _UNRANKED_LEVEL
