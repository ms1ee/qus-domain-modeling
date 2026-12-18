"""Dynamic adder generation."""

import numbers


def create_adder(n):
    """Create a function that adds the fixed number n to its argument.

    Args:
        n: a real number (bool is rejected).

    Returns:
        A callable add(x) returning x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Real):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__doc__ = f"Add {n} to the given value."
    return adder
