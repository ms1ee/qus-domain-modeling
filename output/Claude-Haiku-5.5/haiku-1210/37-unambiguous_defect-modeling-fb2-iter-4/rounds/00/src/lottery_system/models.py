"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


def normalize_text(value: str | None) -> str:
    """Normalize names/groups for case- and whitespace-insensitive comparison."""
    if value is None:
        return ""
    return " ".join(value.split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the prize library.

    avoid_groups: department groups whose members may not win this prize.
    associated_drawer: the lottery person who draws this prize (or None).
    level: prize level, 1 is the highest (First Prize), larger means lower.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 99
