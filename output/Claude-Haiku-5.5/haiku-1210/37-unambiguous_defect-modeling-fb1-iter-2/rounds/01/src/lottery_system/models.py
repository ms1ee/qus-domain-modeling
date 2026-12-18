"""Core data models and shared helpers."""

from dataclasses import dataclass, field
from typing import Optional

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize(text: str) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()


def same_text(a: str, b: str) -> bool:
    """Return True if two strings are equal after normalization."""
    return normalize(a) == normalize(b)


@dataclass(frozen=True)
class User:
    """A team building participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)  # list[str]
    associated_drawer: Optional[str] = None  # str | None


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return same_text(user.department, CHENG_RU_GROUP)
