"""Core data models."""

from __future__ import annotations

from dataclasses import dataclass, field


def normalize_text(value: str) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(value).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize with quantity, avoided department groups and an associated lottery person."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
