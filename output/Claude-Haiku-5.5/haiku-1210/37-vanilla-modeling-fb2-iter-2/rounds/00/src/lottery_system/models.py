"""Core data models for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

DEFAULT_PRIZE_LEVEL = 99

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}
_LEVEL_PATTERN = re.compile(r"\b(First|Second|Third|Fourth|Fifth)\b", re.IGNORECASE)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department groups whose members must not win this prize.
    associated_drawer: the lottery person (e.g. "Chen Qixian") who draws this prize.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)
        if not self.associated_drawer:
            self.associated_drawer = None

    @property
    def level(self) -> int:
        """Prize level derived from the name (First=1 ... Fifth=5). Lower is higher."""
        match = _LEVEL_PATTERN.search(self.name)
        if match is None:
            return DEFAULT_PRIZE_LEVEL
        return _LEVEL_WORDS[match.group(1).lower()]
