"""Core data models shared across the lottery system."""

from dataclasses import dataclass, field

# Special lottery persons referenced by the rule engine.
DRAWER_LI_BIN = "Li Bin"
DRAWER_CHEN_QIXIAN = "Chen Qixian"
DRAWER_JIN_DUO = "Jin Duo"
DRAWER_MA_JIAQI = "Ma Jiaqi"

# Department group that is protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru group"


@dataclass(frozen=True)
class User:
    """A lottery participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: list of department group names whose members are drawn last.
    associated_drawer: name of the lottery person bound to this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
