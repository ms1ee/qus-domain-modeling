"""Core data models and shared helpers for the lottery system."""

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

DEFAULT_LEVEL = 99


def normalize(text) -> str:
    """Normalize a text value for case-insensitive, whitespace-tolerant comparison."""
    if text is None:
        return ""
    return " ".join(str(text).split()).casefold()


def is_same(a, b) -> bool:
    """Return True if two text values refer to the same normalized value."""
    return normalize(a) != "" and normalize(a) == normalize(b)


def is_cheng_ru(department) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return is_same(department, CHENG_RU_GROUP)


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = DEFAULT_LEVEL
