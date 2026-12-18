"""Dynamic adder generation."""

from .numeric import is_number


def create_adder(n):
    """Return a function ``f(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not is_number(n):
        raise TypeError(f"create_adder: 'n' must be int or float, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder
