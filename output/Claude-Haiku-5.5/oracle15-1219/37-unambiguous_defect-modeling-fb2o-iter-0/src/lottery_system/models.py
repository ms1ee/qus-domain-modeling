"""Core data models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# Lottery person names referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Department group name used by the fallback (protection) mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"


def normalize_text(value: Optional[str]) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    if value is None:
        return ""
    return " ".join(value.split()).casefold()


def same_text(a: Optional[str], b: Optional[str]) -> bool:
    """Return True if two texts are equal after normalization (empty never matches)."""
    na = normalize_text(a)
    return bool(na) and na == normalize_text(b)


def is_cheng_ru_group(department: Optional[str]) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return same_text(department, CHENG_RU_GROUP)


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for the lottery.

    avoid_groups: department groups whose members must not win this prize.
    associated_drawer: the lottery person who draws this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None
