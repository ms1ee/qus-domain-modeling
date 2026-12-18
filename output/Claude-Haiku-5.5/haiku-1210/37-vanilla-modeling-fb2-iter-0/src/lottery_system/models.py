"""Core data models."""

from dataclasses import dataclass, field
from typing import Optional

ORDINAL_LEVELS = {"first": 1, "second": 2, "third": 3}
UNRANKED_LEVEL = 99


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be awarded in a lottery round.

    avoid_groups: department groups whose members may not win this prize.
    associated_drawer: the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: Optional[str] = None

    @property
    def level(self) -> int:
        """Prize level derived from the leading ordinal word (1 = highest)."""
        words = self.name.strip().split()
        if not words:
            return UNRANKED_LEVEL
        return ORDINAL_LEVELS.get(words[0].lower(), UNRANKED_LEVEL)
