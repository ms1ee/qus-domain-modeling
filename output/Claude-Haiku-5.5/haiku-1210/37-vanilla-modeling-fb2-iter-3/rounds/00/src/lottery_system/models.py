"""Domain models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Special lottery persons referenced by the lottery rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru group"

# Prize level keywords; lower number means higher prize level.
_LEVEL_KEYWORDS = (("First", 1), ("Second", 2), ("Third", 3))
CUSTOM_PRIZE_LEVEL = 99


def prize_level_from_name(name: str) -> int:
    """Derive the prize level from the prize name (1 = highest). Custom prizes rank last."""
    lowered = name.strip().lower()
    for keyword, level in _LEVEL_KEYWORDS:
        if lowered.startswith(keyword.lower()):
            return level
    return CUSTOM_PRIZE_LEVEL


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

    @property
    def level(self) -> int:
        """Prize level derived from the name (1 is the highest level)."""
        return prize_level_from_name(self.name)
