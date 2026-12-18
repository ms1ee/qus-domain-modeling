"""Domain models for the team building lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
DRAWERS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)

    @property
    def level(self) -> int:
        """Prize level derived from the prize name (1 is the highest)."""
        return prize_level(self.name)


def prize_level(name: str) -> int:
    """Return the level of a prize: First=1, Second=2, Third=3, others=99."""
    lowered = name.lower()
    for level, keyword in ((1, "first prize"), (2, "second prize"), (3, "third prize")):
        if keyword in lowered:
            return level
    return 99
