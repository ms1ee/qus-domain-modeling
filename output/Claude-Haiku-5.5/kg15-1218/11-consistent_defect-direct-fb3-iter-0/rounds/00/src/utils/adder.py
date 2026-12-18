"""Dynamic adder generator."""

import math
import numbers


def create_adder(n):
    """Return a function ``f(x)`` that computes ``x + n``.

    ``n`` must be a real number (bool is rejected) and not NaN.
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
