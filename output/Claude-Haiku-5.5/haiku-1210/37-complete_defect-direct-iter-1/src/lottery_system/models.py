"""Core data models."""

from dataclasses import dataclass, field


@dataclass
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configuration.

    avoid_groups: list of department groups that must not win this prize.
    associated_drawer: name of the lottery person associated with this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
