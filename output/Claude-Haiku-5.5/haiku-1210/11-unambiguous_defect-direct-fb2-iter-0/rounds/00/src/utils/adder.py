"""Dynamic adder generator."""


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise TypeError(f"n must be an int or float, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder
