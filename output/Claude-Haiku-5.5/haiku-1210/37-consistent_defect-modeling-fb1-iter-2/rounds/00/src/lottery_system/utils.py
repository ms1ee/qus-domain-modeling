"""Small helper functions shared across modules."""

from lottery_system.constants import CHENG_RU_GROUP
from lottery_system.models import User


def normalize(text) -> str:
    """Normalize a name or department for case/space-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def is_cheng_ru_member(user: User) -> bool:
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"
