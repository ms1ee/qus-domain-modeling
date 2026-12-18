"""Dynamic adder generator."""

import numbers


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number (booleans are rejected).
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Real):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    def add(x):
        return x + n

    add.__name__ = f"add_{n}"
    add.__doc__ = f"Add {n} to the input value."
    return add
