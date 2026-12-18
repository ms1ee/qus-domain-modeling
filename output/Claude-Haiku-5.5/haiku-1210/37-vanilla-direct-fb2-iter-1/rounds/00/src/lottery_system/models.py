"""Domain models shared by all services."""
from dataclasses import dataclass, field

from lottery_system.constants import CHENG_RU_GROUP


def normalize(text: str) -> str:
    """Normalize a name or department for case-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def is_cheng_ru(department: str) -> bool:
    """Return True if the department is the protected Cheng Ru group."""
    return normalize(department) == normalize(CHENG_RU_GROUP)


@dataclass
class User:
    """A team building participant."""
    name: str
    department: str


@dataclass
class Prize:
    """A prize with its lottery configuration."""
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
