"""Universal numeric comparison."""

import math
import numbers


def _ensure_number(value, name):
    """Raise TypeError for non-real-number inputs and ValueError for NaN."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    _ensure_number(a, "a")
    _ensure_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
