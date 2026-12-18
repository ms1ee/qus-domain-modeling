"""Core data models for the team building lottery system."""

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

_LEVEL_KEYWORDS = (("first prize", 1), ("second prize", 2), ("third prize", 3))
CUSTOM_PRIZE_LEVEL = 99


def prize_level_from_name(name: str) -> int:
    """Return the prize level (1 = highest). Custom prizes get a low priority level."""
    lowered = name.strip().lower()
    for keyword, level in _LEVEL_KEYWORDS:
        if lowered.startswith(keyword):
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
        return prize_level_from_name(self.name)
