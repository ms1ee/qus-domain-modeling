"""Core data models and shared constants."""
from __future__ import annotations

from dataclasses import dataclass, field

# Special department group used by the fallback (protection) rule.
CHENG_RU_GROUP = "Cheng Ru group"

# Lottery persons referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize(text: str) -> str:
    """Normalize a name/department for case- and whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A lottery participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
