"""Core data models and shared helpers for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
UNRANKED_LEVEL = 99


def normalize(text: str) -> str:
    """Normalize a name or department for case/whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def same_name(a: str | None, b: str | None) -> bool:
    """Return True when both values are present and equal after normalization."""
    if a is None or b is None:
        return False
    return normalize(a) == normalize(b)


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level(name: str) -> int:
    """Derive the prize level from its name (1 = highest). Custom prizes rank last."""
    lowered = normalize(name)
    if lowered.startswith("first"):
        return 1
    if lowered.startswith("second"):
        return 2
    if lowered.startswith("third"):
        return 3
    return UNRANKED_LEVEL
