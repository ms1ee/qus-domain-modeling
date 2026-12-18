"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


def normalize(text: str) -> str:
    """Normalize a text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass
class User:
    """A candidate participant in the lottery."""

    name: str
    department: str

    def key(self) -> str:
        """Identity key used for duplicate detection and winner tracking."""
        return normalize(self.name)


@dataclass
class Prize:
    """A prize configured for one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
