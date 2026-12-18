"""Numeric comparison and dynamic adder generation."""

import numbers


def _check_real(value, name):
    """Raise TypeError unless value is a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _is_nan(value):
    return value != value  # NaN is the only value not equal to itself


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number.
    """
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
