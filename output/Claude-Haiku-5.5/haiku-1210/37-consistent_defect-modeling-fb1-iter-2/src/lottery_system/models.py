"""Core data models."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

_ORDINAL_WORDS = {
    "grand": 0,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}

UNKNOWN_LEVEL = 999


def prize_level(name: str) -> int:
    """Derive a prize level from its name (e.g. 'First Prize - ...' -> 1).

    Lower numbers are higher prize levels. Unknown names get the lowest level.
    """
    for word in re.findall(r"[a-z]+", name.lower()):
        if word in _ORDINAL_WORDS:
            return _ORDINAL_WORDS[word]
    return UNKNOWN_LEVEL


@dataclass(frozen=True)
class User:
    name: str
    department: str


@dataclass
class Prize:
    name: str
    quantity: int
    avoid_groups: list = field(default_factory=list)  # list[str]
    associated_drawer: Optional[str] = None           # str | None

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)

    @property
    def level(self) -> int:
        return prize_level(self.name)
