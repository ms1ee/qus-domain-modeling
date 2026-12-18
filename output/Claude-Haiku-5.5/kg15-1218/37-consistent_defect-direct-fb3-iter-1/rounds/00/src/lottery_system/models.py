"""Core data models and shared helpers for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

# Lottery person names with special rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Keyword identifying the "Cheng Ru group" used by the fallback mechanism.
CHENG_RU_KEYWORD = "cheng ru"


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize level with its lottery configuration.

    avoid_groups: department groups whose members are drawn only after other members.
    associated_drawer: the lottery person associated with this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def normalize_text(text: str) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(text.split()).lower()


def same_group(first: str, second: str) -> bool:
    """Return True if two department group names refer to the same group."""
    return normalize_text(first) == normalize_text(second)


def is_cheng_ru_group(department: str) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return CHENG_RU_KEYWORD in normalize_text(department)
