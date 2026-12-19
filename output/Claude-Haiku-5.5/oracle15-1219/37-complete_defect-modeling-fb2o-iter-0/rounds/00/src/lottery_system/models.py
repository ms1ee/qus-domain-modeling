"""Core data models for the lottery system."""

from dataclasses import dataclass, field
from typing import Optional


# Business constants derived from the PRD
CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


@dataclass(frozen=True)
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: list[str] of department groups that must not win this prize.
    associated_drawer: name of the lottery person bound to this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)
    associated_drawer: Optional[str] = None
