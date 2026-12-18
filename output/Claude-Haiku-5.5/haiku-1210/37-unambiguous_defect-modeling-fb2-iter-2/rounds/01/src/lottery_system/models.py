"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field


# Special group and lottery person names used by the rule engine.
CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round.

    level: higher value means higher prize level (used for summary ordering).
    """

    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 0
