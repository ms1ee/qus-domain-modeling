"""Core data models shared by all services."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round.

    ``level`` follows the convention: 1 is the highest prize, larger numbers
    are lower prizes. ``avoid_groups`` lists department names that must not
    win this prize. ``associated_drawer`` is the lottery person bound to the
    prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 0
    is_preset: bool = False
