"""Core data models and shared constants."""

from __future__ import annotations

from dataclasses import dataclass, field


# Special names / groups referenced by the lottery rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"


def normalize(text: str | None) -> str:
    """Normalize a name/department for case- and whitespace-insensitive comparison."""
    if text is None:
        return ""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant in the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
