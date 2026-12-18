"""Domain models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Department group that receives "Cheng Ru group" protection.
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery persons with special rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize_group(name: str | None) -> str:
    """Normalize a department/group name for comparison (case and spacing insensitive)."""
    return " ".join((name or "").split()).casefold()


def is_cheng_ru_group(department: str | None) -> bool:
    """True if the department is the Cheng Ru group."""
    return normalize_group(department) == normalize_group(CHENG_RU_GROUP)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
