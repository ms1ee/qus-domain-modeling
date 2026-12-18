"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department groups whose members are drawn after other members.
    associated_drawer: the lottery person associated with this prize, or None.
    level: prize level (1 is the highest). None means no level (sorted last).
    is_preset: True when the prize comes from the preset prize library.
    """

    name: str
    quantity: int
    avoid_groups: Optional[list[str]] = None
    associated_drawer: Optional[str] = None
    level: Optional[int] = None
    is_preset: bool = False

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)
