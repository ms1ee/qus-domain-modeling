"""Numeric comparison utilities."""

import math


def _validate_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    _validate_number(a, "a")
    _validate_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
