"""Domain models used across the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    avoid_groups: department groups that must not win this prize.
    associated_drawer: the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
