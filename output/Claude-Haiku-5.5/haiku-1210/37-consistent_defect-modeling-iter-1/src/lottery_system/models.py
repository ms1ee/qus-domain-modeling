"""Domain models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Special lottery person and department names referenced by the rule engine.
CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


@dataclass
class User:
    """A lottery participant belonging to a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department names whose members are drawn after other members.
    associated_drawer: the lottery person bound to this prize (may be None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level(prize_name: str) -> int:
    """Return a numeric level where a smaller number means a higher prize level.

    "First ..." -> 1, "Second ..." -> 2, "Third ..." -> 3; other prizes rank last.
    """
    lowered = prize_name.strip().lower()
    if lowered.startswith("first"):
        return 1
    if lowered.startswith("second"):
        return 2
    if lowered.startswith("third"):
        return 3
    return 99
