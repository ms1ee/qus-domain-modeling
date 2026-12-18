"""Core data models."""

from dataclasses import dataclass


@dataclass
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round.

    avoid_groups: department groups whose members are not eligible.
    associated_drawer: lottery person name for this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str]
    associated_drawer: str | None
