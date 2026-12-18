"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the team building list."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    name: display name of the prize, e.g. "Third Prize - Movie Tickets".
    quantity: number of winners to draw for this prize.
    avoid_groups: department groups whose members are excluded from this prize.
    associated_drawer: name of the lottery person bound to this prize (or None).
    level: prize level, lower number means higher prize (1 = highest).
    sort_order: 1-based position in the current draw sequence.
    is_preset: True when the prize comes from the preset prize library.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 0
    sort_order: int = 0
    is_preset: bool = False
