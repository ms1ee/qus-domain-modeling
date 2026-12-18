"""Core data models for the lottery system."""

from dataclasses import dataclass, field

PRIZE_LEVEL_KEYWORDS = (
    ("First Prize", 1),
    ("Second Prize", 2),
    ("Third Prize", 3),
)
CUSTOM_PRIZE_LEVEL = 4


def prize_level(name: str) -> int:
    """Return the prize level (1 = highest). Custom prizes get the lowest level."""
    normalized = (name or "").strip().casefold()
    for keyword, level in PRIZE_LEVEL_KEYWORDS:
        if normalized.startswith(keyword.casefold()):
            return level
    return CUSTOM_PRIZE_LEVEL


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    @property
    def level(self) -> int:
        return prize_level(self.name)
