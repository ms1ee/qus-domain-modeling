"""Universal numeric comparator."""

import math
import numbers


def _check_real(value, name):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input (bool is rejected) and
    ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
