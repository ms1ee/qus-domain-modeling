"""Core data models and shared constants for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"

UNRANKED_LEVEL = 99

_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3}


def normalize(text: str | None) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    return " ".join((text or "").split()).casefold()


def is_cheng_ru_group(department: str) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return normalize(department) == normalize(CHENG_RU_GROUP)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the prize library."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level(prize_name: str) -> int:
    """Return the prize level (1 = highest). Unranked prizes get a low rank."""
    lowered = normalize(prize_name)
    for word, level in _LEVEL_WORDS.items():
        if lowered.startswith(word + " prize"):
            return level
    return UNRANKED_LEVEL
