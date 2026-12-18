"""Domain models for the team building lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A lottery participant belonging to a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for one lottery round.

    avoid_groups: department groups whose members are drawn only after
        all other eligible members.
    associated_drawer: the lottery person who draws this prize (e.g. "Li Bin").
    level: prize level used for result ordering (higher is better).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 0
