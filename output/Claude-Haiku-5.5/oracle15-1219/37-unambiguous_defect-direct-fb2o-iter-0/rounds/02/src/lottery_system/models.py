"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field

# Special names referenced by the lottery rule engine.
CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"


def normalize(text: str) -> str:
    """Normalize a name or group label for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A team member participating in the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn during one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
