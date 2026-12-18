"""Core data models and shared helpers for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


def normalize_text(value: str | None) -> str:
    """Return a normalized form of a text value for case-insensitive comparison."""
    return (value or "").strip().casefold()


@dataclass(frozen=True)
class User:
    """A person who may take part in the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


_LEVEL_KEYWORDS = [
    (re.compile(r"\bfirst\b", re.IGNORECASE), 1),
    (re.compile(r"\bsecond\b", re.IGNORECASE), 2),
    (re.compile(r"\bthird\b", re.IGNORECASE), 3),
]
_UNKNOWN_LEVEL_RANK = 99


def prize_level_rank(name: str) -> int:
    """Return the level rank of a prize (1 = highest). Unknown levels rank last."""
    for pattern, rank in _LEVEL_KEYWORDS:
        if pattern.search(name or ""):
            return rank
    return _UNKNOWN_LEVEL_RANK


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes sorted from high to low level, keeping relative order for ties."""
    return sorted(prizes, key=lambda prize: prize_level_rank(prize.name))
