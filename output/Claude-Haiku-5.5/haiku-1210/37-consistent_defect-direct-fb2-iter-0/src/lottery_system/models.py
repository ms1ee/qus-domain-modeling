"""Core data models."""

from __future__ import annotations

from dataclasses import dataclass, field


def normalize(text: str) -> str:
    """Normalize a name or group for case-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize level with its lottery rules.

    avoid_groups: department groups whose members are drawn after other members.
    associated_drawer: the lottery person who draws this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
