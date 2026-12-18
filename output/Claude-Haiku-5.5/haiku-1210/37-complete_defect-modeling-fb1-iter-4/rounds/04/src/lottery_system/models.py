"""Core data models for the lottery system."""
from dataclasses import dataclass, field


def normalize(text: str | None) -> str:
    """Normalize a name or group label for case/whitespace-insensitive comparison."""
    if text is None:
        return ""
    return " ".join(text.split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""
    name: str
    department: str


@dataclass
class Prize:
    """A prize with quantity, avoidance groups and an associated lottery person."""
    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
