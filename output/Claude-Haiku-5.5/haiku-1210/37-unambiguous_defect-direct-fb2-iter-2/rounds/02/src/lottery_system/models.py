"""Core data models."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the lottery.

    avoid_groups: department names whose members cannot win this prize.
    associated_drawer: name of the lottery person bound to this prize, or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
