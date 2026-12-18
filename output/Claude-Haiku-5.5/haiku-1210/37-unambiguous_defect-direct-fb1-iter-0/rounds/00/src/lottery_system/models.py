"""Core data models."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize with its quantity, avoidance groups and associated lottery person."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None
