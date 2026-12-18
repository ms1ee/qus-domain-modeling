"""Core data models and shared helpers."""
from __future__ import annotations

from dataclasses import dataclass, field

# Special lottery persons and groups referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"

_LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))
_UNRANKED_LEVEL = 99


@dataclass(frozen=True)
class User:
    name: str
    department: str


@dataclass
class Prize:
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def normalize(text: str | None) -> str:
    """Case-insensitive, whitespace-insensitive comparison key."""
    if not text:
        return ""
    return " ".join(text.split()).casefold()


def same_name(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return False
    return normalize(a) == normalize(b)


def is_cheng_ru(user: User) -> bool:
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def prize_level(name: str) -> int:
    """Return prize level (1 = highest). Unrecognised prizes sort last."""
    lowered = name.casefold()
    for keyword, level in _LEVEL_KEYWORDS:
        if keyword in lowered:
            return level
    return _UNRANKED_LEVEL


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Stable sort from highest prize level to lowest."""
    return sorted(prizes, key=lambda p: prize_level(p.name))
