"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
DRAWERS = (LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round."""

    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)
    associated_drawer: str | None = None
