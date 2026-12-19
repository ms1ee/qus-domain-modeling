"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field
from typing import Optional


# Special lottery persons
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Department groups referenced by special rules
CHENG_RU_GROUP = "Cheng Ru group"
PRODUCT_DEPARTMENT = "Product Department"
TECHNOLOGY_DEPARTMENT = "Technology Department"

LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round.

    avoid_groups: department groups whose members are drawn after all other members.
    associated_drawer: the lottery person bound to this prize (or None).
    level: prize level, higher value means higher prize grade (used for summaries).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None
    level: int = 0

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)
