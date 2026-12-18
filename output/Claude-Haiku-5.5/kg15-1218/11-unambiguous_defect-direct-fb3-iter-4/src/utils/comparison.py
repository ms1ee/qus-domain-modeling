"""Numeric comparison and dynamic adder generation."""

import math


def _check_number(value, name):
    """Ensure ``value`` is a real, non-NaN int or float (bools are rejected)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(
            f"{name} must be an int or float, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float.
        ValueError: if either argument is NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def create_adder(n):
    """Return a function ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not an int or float.
        ValueError: if ``n`` is NaN.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
