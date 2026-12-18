"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize_name(value: str | None) -> str | None:
    """Normalize a name for case-insensitive comparison; returns None for empty values."""
    if value is None:
        return None
    normalized = value.strip().casefold()
    return normalized or None


def same_name(a: str | None, b: str | None) -> bool:
    """Return True if two names refer to the same value (case-insensitive, trimmed)."""
    na = normalize_name(a)
    return na is not None and na == normalize_name(b)


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
