"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize with its quantity, avoided department groups and lottery person."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
