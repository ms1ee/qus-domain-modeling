"""Core data models."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A lottery participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: list of department groups whose members are drawn only after others.
    associated_drawer: name of the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


_LEVEL_PREFIXES = (
    ("first prize", 1),
    ("second prize", 2),
    ("third prize", 3),
)


def prize_level(name: str) -> int:
    """Return the prize level (1 = highest). Unrecognized prizes get the lowest level."""
    lowered = name.strip().lower()
    for prefix, level in _LEVEL_PREFIXES:
        if lowered.startswith(prefix):
            return level
    return 99
