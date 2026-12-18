"""Domain models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class User:
    """A participant of the team building event."""

    name: str
    department: str

    def __str__(self) -> str:
        return f"{self.name} ({self.department})"


# Prize level is inferred from the prize name prefix (1 = highest).
_LEVEL_KEYWORDS = (
    ("first", 1),
    ("second", 2),
    ("third", 3),
)
_DEFAULT_LEVEL = 4


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    @property
    def level(self) -> int:
        """Prize level: 1 is the highest, larger numbers are lower levels."""
        lowered = self.name.strip().lower()
        for keyword, level in _LEVEL_KEYWORDS:
            if lowered.startswith(keyword):
                return level
        return _DEFAULT_LEVEL
