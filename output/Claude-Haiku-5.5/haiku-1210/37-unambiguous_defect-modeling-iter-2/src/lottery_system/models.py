"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Prize level is derived from the leading keyword of the prize name.
# Lower value means higher prize level. Unknown prizes are placed last.
LEVEL_KEYWORDS = {"first": 1, "second": 2, "third": 3}
CUSTOM_PRIZE_LEVEL = 99


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    avoid_groups: department groups whose members must not win this prize.
    associated_drawer: the lottery person assigned to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    @property
    def level(self) -> int:
        """Prize level derived from the name (1 = highest)."""
        words = self.name.strip().split()
        if not words:
            return CUSTOM_PRIZE_LEVEL
        return LEVEL_KEYWORDS.get(words[0].lower(), CUSTOM_PRIZE_LEVEL)
