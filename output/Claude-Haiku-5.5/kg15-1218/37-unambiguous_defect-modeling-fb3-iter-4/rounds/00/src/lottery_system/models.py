"""Core data models and shared constants."""
from dataclasses import dataclass, field

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)
CHENG_RU_GROUP = "Cheng Ru group"


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""
    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""
    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)  # list[str]
    associated_drawer: str | None = None
