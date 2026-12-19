"""Universal numeric comparator."""

import math
import numbers


def _check_numeric(value):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"expected a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError("NaN cannot be compared")


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_numeric(a)
    _check_numeric(b)
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
