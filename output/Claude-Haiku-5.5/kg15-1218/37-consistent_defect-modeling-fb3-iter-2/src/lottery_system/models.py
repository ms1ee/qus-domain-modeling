"""Domain models used across the lottery system."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_PRIZE_LEVEL = 99
_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3}


def parse_prize_level(name: str) -> int:
    """Return the prize level (1 = highest) inferred from a prize name.

    "First Prize ..." -> 1, "Second Prize ..." -> 2, "Third Prize ..." -> 3.
    Any other name gets the lowest priority level.
    """
    words = str(name or "").strip().lower().split()
    if len(words) >= 2 and words[1] == "prize" and words[0] in _LEVEL_WORDS:
        return _LEVEL_WORDS[words[0]]
    return DEFAULT_PRIZE_LEVEL


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] | None = None
    associated_drawer: str | None = None
    level: int | None = None

    def __post_init__(self) -> None:
        self.avoid_groups = list(self.avoid_groups) if self.avoid_groups else []
        if self.level is None:
            self.level = parse_prize_level(self.name)
