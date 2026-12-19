"""Core data models and rule constants for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

# Department group whose members receive the fallback (protection) rule.
CHENG_RU_GROUP = "Cheng Ru group"

# Lottery person with the special rule: only previous winners are filtered.
LI_BIN = "Li Bin"

# Lottery person subject to the Cheng Ru group fallback rule.
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose round results feed the fallback check.
PROTECTION_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")

# Lottery persons offered when configuring a prize.
LOTTERY_PERSONS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")


@dataclass(frozen=True)
class User:
    """A team member eligible for the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configuration.

    avoid_groups: list of department groups whose members are drawn last.
    associated_drawer: the lottery person bound to this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
