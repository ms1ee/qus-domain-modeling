"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""
    name: str
    department: str


@dataclass
class Prize:
    """A prize in the lottery prize library."""
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
