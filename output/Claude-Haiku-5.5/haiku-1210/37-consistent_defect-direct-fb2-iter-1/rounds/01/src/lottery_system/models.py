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
