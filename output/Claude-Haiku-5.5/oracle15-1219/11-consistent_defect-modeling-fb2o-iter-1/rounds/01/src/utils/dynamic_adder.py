"""Dynamic Adder Generator: builds addition functions from parameters."""

import math
import numbers


def create_adder(n):
    """Create a function that adds the fixed amount ``n`` to its argument.

    Args:
        n: the increment (int or float, bool excluded).

    Returns:
        A callable ``add(x)`` returning ``x + n``.

    Raises:
        TypeError: if n is not a real number.
        ValueError: if n is NaN.
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Real):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")
    if isinstance(n, float) and math.isnan(n):
        raise ValueError("n must not be NaN")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
