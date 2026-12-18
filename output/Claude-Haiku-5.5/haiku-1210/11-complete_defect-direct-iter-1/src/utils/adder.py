"""Dynamic Adder Generator."""

import math
import numbers


def create_adder(n):
    """Return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number (bool is rejected),
    and ValueError if ``n`` is NaN.
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Real):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")
    if isinstance(n, float) and math.isnan(n):
        raise ValueError("n must not be NaN")

    addend = n

    def adder(x):
        return x + addend

    adder.__name__ = f"add_{addend}"
    adder.__doc__ = f"Add {addend} to the given value."
    return adder
