"""Core data models."""

from dataclasses import dataclass


@dataclass
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    level: prize rank, 1 is the highest (First Prize). Unknown levels use 999.
    """

    name: str
    quantity: int
    avoid_groups: list[str]
    associated_drawer: str | None
    level: int = 999
