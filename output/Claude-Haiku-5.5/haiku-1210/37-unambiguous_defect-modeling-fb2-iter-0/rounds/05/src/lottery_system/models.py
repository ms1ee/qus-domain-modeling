"""Core data models for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

UNRANKED_LEVEL = 999

_LEVEL_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"\bgrand\b", re.IGNORECASE), 0),
    (re.compile(r"\b(first|1st)\b", re.IGNORECASE), 1),
    (re.compile(r"\b(second|2nd)\b", re.IGNORECASE), 2),
    (re.compile(r"\b(third|3rd)\b", re.IGNORECASE), 3),
)


def get_prize_level(prize_name: str) -> int:
    """Return the prize level derived from the prize name (lower = higher prize).

    Names containing "First"/"Second"/"Third" (or "Grand") are ranked;
    any other name is placed after all ranked prizes.
    """
    text = prize_name or ""
    for pattern, level in _LEVEL_PATTERNS:
        if pattern.search(text):
            return level
    return UNRANKED_LEVEL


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
