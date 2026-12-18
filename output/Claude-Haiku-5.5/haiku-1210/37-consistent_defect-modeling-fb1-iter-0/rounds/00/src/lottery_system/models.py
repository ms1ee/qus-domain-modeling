"""Core domain models."""

from dataclasses import dataclass, field
from typing import Optional

LEVEL_KEYWORDS = ("first", "second", "third")


def normalize_text(value: str) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(value).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None

    @property
    def level(self) -> int:
        """Prize level: 1 is the highest (First), larger numbers are lower prizes."""
        lowered = self.name.strip().lower()
        for index, keyword in enumerate(LEVEL_KEYWORDS, start=1):
            if lowered.startswith(keyword):
                return index
        return len(LEVEL_KEYWORDS) + 1
