"""Dynamic adder generator."""

from typing import Callable

from src.utils._common import check_real_number


def create_adder(n) -> Callable:
    """Return a function ``f(x)`` that computes ``x + n``.

    ``n`` must be a real number (booleans are rejected).
    """
    check_real_number(n, "n")
    offset = n

    def adder(x):
        return x + offset

    adder.__doc__ = f"Add {offset} to x."
    return adder
