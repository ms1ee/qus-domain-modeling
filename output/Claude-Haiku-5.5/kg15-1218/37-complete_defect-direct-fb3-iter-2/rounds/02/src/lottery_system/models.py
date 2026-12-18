"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A team building participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round.

    avoid_groups: department groups whose members are excluded from this prize.
    associated_drawer: name of the lottery person associated with this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
