"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department groups whose members are excluded from this prize.
    associated_drawer: the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    @property
    def level(self) -> int:
        """Prize level derived from the name prefix (1 = highest).

        Prizes without a recognised level keyword get the lowest priority.
        """
        lowered = self.name.strip().lower()
        for keyword, level in (("first", 1), ("second", 2), ("third", 3)):
            if lowered.startswith(keyword):
                return level
        return 99
