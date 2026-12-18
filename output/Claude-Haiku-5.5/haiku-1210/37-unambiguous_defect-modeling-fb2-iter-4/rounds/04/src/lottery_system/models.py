"""Core data models for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CUSTOM_PRIZE_LEVEL = 99
_LEVEL_PATTERN = re.compile(r"^\s*(First|Second|Third)\s+Prize\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}


def normalize_text(value: str | None) -> str:
    """Normalize names/groups for case- and whitespace-insensitive comparison."""
    if value is None:
        return ""
    return " ".join(value.split()).casefold()


def parse_prize_level(name: str) -> int:
    """Derive prize level from the name prefix (First=1, Second=2, Third=3).

    Custom prizes without a standard prefix get the lowest level.
    """
    match = _LEVEL_PATTERN.match(name or "")
    if match:
        return _LEVEL_VALUES[match.group(1).lower()]
    return CUSTOM_PRIZE_LEVEL


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the prize library.

    avoid_groups: department groups whose members may not win this prize.
    associated_drawer: the lottery person who draws this prize (or None).
    level: prize level, 1 is the highest (First Prize), larger means lower.
           If not given explicitly, it is derived from the prize name.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = CUSTOM_PRIZE_LEVEL

    def __post_init__(self) -> None:
        if self.level == CUSTOM_PRIZE_LEVEL:
            self.level = parse_prize_level(self.name)
