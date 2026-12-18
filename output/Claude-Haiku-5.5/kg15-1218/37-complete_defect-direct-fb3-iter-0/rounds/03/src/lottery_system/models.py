"""Core data models for the lottery system."""

from dataclasses import dataclass, field


def normalize(text: str) -> str:
    """Normalize a text value for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
