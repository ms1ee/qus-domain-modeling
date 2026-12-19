"""Dynamic adder generator."""

import numbers


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a number (booleans are rejected).
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Number):
        raise TypeError(f"expected a number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
