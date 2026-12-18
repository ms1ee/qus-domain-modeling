"""Core data models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"


def normalize(text: str | None) -> str:
    """Return a case-insensitive, whitespace-trimmed form of a text value."""
    return (text or "").strip().casefold()


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str

    def is_cheng_ru_member(self) -> bool:
        """Return True if this user belongs to the Cheng Ru group."""
        return normalize(self.department) == normalize(CHENG_RU_GROUP)


@dataclass
class Prize:
    """A prize configured for one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
