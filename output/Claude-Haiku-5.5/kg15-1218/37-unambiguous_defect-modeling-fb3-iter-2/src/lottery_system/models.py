"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field
from typing import Optional


# Lottery persons that can be associated with prizes.
LOTTERY_PERSONS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")

# Fallback (Cheng Ru group protection) configuration.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_DRAWER = "Ma Jiaqi"

# Special rule configuration.
RELAXED_DRAWER = "Li Bin"

# Keyword identifying the "Cheng Ru group" department.
CHENG_RU_KEYWORD = "cheng ru"

_LEVEL_KEYWORDS = ("first", "second", "third", "fourth", "fifth")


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
    avoid_groups: list = field(default_factory=list)  # list[str]
    associated_drawer: Optional[str] = None


def normalize_text(value) -> str:
    """Normalize text for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(value).split()).casefold()


def is_cheng_ru_user(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return CHENG_RU_KEYWORD in normalize_text(user.department)


def prize_level(prize_name: str) -> int:
    """Derive the prize level from its name prefix (First=1, Second=2, ...).

    Prizes without a recognised level prefix are ranked after all leveled prizes.
    """
    lowered = normalize_text(prize_name)
    for level, keyword in enumerate(_LEVEL_KEYWORDS, start=1):
        if lowered.startswith(keyword):
            return level
    return len(_LEVEL_KEYWORDS) + 1
