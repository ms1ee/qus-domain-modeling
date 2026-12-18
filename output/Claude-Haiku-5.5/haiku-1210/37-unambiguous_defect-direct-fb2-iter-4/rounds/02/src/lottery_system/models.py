"""Core data models and shared helper functions for the lottery system."""

from dataclasses import dataclass, field

CHENG_RU_GROUP = "Cheng Ru Group"


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def normalize_text(text: str) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def is_cheng_ru(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)


def prize_rank(name: str) -> int:
    """Return a numeric level for a prize name; smaller means higher level."""
    lower = normalize_text(name)
    levels = (
        ("grand", 0),
        ("special", 0),
        ("first", 1),
        ("second", 2),
        ("third", 3),
    )
    for keyword, rank in levels:
        if lower.startswith(keyword):
            return rank
    return 99
