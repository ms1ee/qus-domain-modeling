"""Core data models."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A team building participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    avoid_groups: department groups whose members are drawn only after
                  other eligible members.
    associated_drawer: the lottery person bound to this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
