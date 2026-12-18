"""Numeric Comparator."""

import math
import numbers


def _check_number(value, name):
    """Ensure ``value`` is a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} is NaN and cannot be compared")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
