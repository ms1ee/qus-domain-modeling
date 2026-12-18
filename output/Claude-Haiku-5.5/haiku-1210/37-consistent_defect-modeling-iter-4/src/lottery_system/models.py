"""Core data models and shared constants for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

# Special lottery persons referenced by the lottery rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru group"

LOTTERY_PERSONS = [LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI]


def same_text(value: str) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(value).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    avoid_groups: department groups whose members are drawn only after other members.
    associated_drawer: the lottery person associated with this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
