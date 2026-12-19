"""Domain models for the team building lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

CHENG_RU_GROUP = "Cheng Ru group"

DRAWER_CHEN_QIXIAN = "Chen Qixian"
DRAWER_JIN_DUO = "Jin Duo"
DRAWER_MA_JIAQI = "Ma Jiaqi"
DRAWER_LI_BIN = "Li Bin"


@dataclass(frozen=True)
class User:
    """A participant of the lottery."""

    name: str
    department: str

    @property
    def is_cheng_ru_member(self) -> bool:
        return self.department == CHENG_RU_GROUP


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    level: higher number means a higher-ranked prize (used for summary ordering).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None
    level: int = 0
    is_custom: bool = True
