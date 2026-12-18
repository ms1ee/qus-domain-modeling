"""Core data models and shared constants."""

from __future__ import annotations

from dataclasses import dataclass, field

# Special lottery persons and groups referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"

_LEVEL_PREFIXES = (
    ("First Prize", 1),
    ("Second Prize", 2),
    ("Third Prize", 3),
)


@dataclass
class User:
    """A participant in the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level_rank(name: str) -> int:
    """Return the level rank of a prize (1 = highest). Unrecognized prizes rank lowest."""
    for prefix, rank in _LEVEL_PREFIXES:
        if name.startswith(prefix):
            return rank
    return len(_LEVEL_PREFIXES) + 1
