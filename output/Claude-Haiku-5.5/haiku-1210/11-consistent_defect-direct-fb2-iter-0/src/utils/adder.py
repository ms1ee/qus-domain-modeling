"""Dynamic adder generator."""

import numbers


def create_adder(n):
    """Return a function ``f(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number (booleans are rejected).
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Real):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
