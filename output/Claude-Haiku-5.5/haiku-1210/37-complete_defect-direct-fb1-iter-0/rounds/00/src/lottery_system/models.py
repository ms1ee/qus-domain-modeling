"""Core data models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Department group that is protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery persons (drawers) referenced by the business rules.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

DRAWER_OPTIONS: tuple[str, ...] = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
