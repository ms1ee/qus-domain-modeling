"""Core domain models."""

from dataclasses import dataclass, field


def normalize_text(text: str) -> str:
    """Normalize names/groups for case-insensitive comparison."""
    return " ".join(text.split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant with name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def prize_level(name: str) -> int:
    """Return prize level (1 = highest). Unrecognized names fall to the lowest level."""
    lowered = name.strip().lower()
    for level, keyword in enumerate(("first", "second", "third"), start=1):
        if lowered.startswith(keyword):
            return level
    return 4
