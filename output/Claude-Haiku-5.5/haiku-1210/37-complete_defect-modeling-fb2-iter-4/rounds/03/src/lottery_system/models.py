"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def same_text(first: str, second: str) -> bool:
    """Case-insensitive, whitespace-tolerant comparison of two strings."""
    return first.strip().casefold() == second.strip().casefold()
