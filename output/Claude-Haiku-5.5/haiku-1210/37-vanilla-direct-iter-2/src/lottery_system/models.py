"""Domain models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"

DRAWERS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)


def names_equal(a: str | None, b: str | None) -> bool:
    """Case-insensitive, whitespace-tolerant comparison of two names."""
    if a is None or b is None:
        return False
    return a.strip().casefold() == b.strip().casefold()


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
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
