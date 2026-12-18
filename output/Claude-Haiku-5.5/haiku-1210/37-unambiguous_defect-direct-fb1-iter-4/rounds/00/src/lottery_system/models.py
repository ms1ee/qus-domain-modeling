"""Core data models and shared helpers for the lottery system."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize(text: str) -> str:
    """Normalize a name or group for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass
class User:
    name: str
    department: str

    def is_in_group(self, group: str) -> bool:
        return normalize(self.department) == normalize(group)


@dataclass
class Prize:
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}


def prize_level(name: str) -> int:
    """Return the prize level derived from its name (1 = highest). Unknown levels sort last."""
    lowered = name.casefold()
    for word, level in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return level
    return 999


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from highest level to lowest; keep configured order within the same level."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level(item[1].name), item[0]))
    return [prize for _, prize in indexed]
