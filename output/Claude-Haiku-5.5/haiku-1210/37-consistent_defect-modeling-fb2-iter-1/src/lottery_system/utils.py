"""Small helper functions shared across modules."""

from lottery_system.constants import PROTECTED_GROUP


def norm(text) -> str:
    """Normalize a string for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def is_protected_group(department: str) -> bool:
    """Return True if the department is the protected 'Cheng Ru group'."""
    return norm(department) == norm(PROTECTED_GROUP)


def ordinal(n: int) -> str:
    """Return the English ordinal representation of n (1 -> 1st, 2 -> 2nd)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
