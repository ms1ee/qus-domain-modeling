"""Core data models and shared helpers for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize_text(value: str | None) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    if not value:
        return ""
    return " ".join(str(value).split()).casefold()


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


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)


def is_same_person(name: str | None, target: str) -> bool:
    """Return True if a person name matches the target name."""
    return normalize_text(name) == normalize_text(target)


def prize_level(prize_name: str) -> int:
    """Derive the prize level from its name (1 = highest). Unknown levels sort last."""
    lowered = prize_name.strip().casefold()
    for level, word in enumerate(("first", "second", "third"), start=1):
        if lowered.startswith(word):
            return level
    return 999
