"""Core data models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Department group that is protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru group"

# Lottery person whose prizes ignore the avoidance-group rule.
SPECIAL_DRAWER = "Li Bin"

# Lottery person whose prize pool may be forced to the Cheng Ru group.
FALLBACK_DRAWER = "Ma Jiaqi"

# Lottery persons whose draw results feed the fallback check.
PROTECTION_DRAWERS = ("Chen Qixian", "Jin Duo")

# All known lottery persons (used for CLI hints).
DRAWERS = ("Li Bin", "Chen Qixian", "Jin Duo", "Ma Jiaqi")


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    is_preset: bool = False
