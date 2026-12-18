from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LOTTERY_PERSONS = (LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI)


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
    associated_drawer: Optional[str] = None

    @property
    def level(self) -> int:
        """Numeric prize level: 1 is the highest (First Prize), larger is lower."""
        for prefix, lvl in (("First Prize", 1), ("Second Prize", 2), ("Third Prize", 3)):
            if self.name.startswith(prefix):
                return lvl
        return 99


@dataclass
class ControlCommand:
    """A manual control command issued during the lottery process."""

    command_type: str
    issued_at: datetime = field(default_factory=datetime.now)
