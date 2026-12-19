"""Dynamic adder generation."""

from ._validation import ensure_number


def create_adder(n):
    """Create a function that adds ``n`` to its argument.

    Returns:
        callable(x) -> x + n

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    ensure_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder
