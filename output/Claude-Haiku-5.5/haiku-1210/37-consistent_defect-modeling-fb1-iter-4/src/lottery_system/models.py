"""Core domain models for the team building lottery system."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for one lottery round.

    avoid_groups: department names whose members are drawn only after other members.
    associated_drawer: the lottery person assigned to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None


PRIZE_LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))
DEFAULT_PRIZE_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Return the prize level derived from its name; smaller means higher prize."""
    lowered = prize_name.strip().lower()
    for keyword, level in PRIZE_LEVEL_KEYWORDS:
        if lowered.startswith(keyword):
            return level
    return DEFAULT_PRIZE_LEVEL
