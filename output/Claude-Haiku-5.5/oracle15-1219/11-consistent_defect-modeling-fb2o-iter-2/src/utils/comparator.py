"""Numeric comparator."""

from src.utils._common import check_real_number


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric inputs (booleans are rejected)
    and ValueError for NaN.
    """
    check_real_number(a, "a")
    check_real_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
