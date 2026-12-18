"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field

# Department group that receives fallback protection for Ma Jiaqi's prize pool.
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery persons with special rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _normalize_group(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def is_cheng_ru_group(department: str) -> bool:
    """Case- and whitespace-insensitive check for the Cheng Ru Group department."""
    return _normalize_group(department) == _normalize_group(CHENG_RU_GROUP)


def same_group(a: str, b: str) -> bool:
    """Case- and whitespace-insensitive department comparison."""
    return _normalize_group(a) == _normalize_group(b)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
