"""Dynamic adder generation."""

from ._common import is_number


def create_adder(n):
    """Return a function adder(x) that returns x + n.

    Raises TypeError if n is not a number, or if the returned function
    is called with a non-numeric value.
    """
    if not is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not is_number(x):
            raise TypeError("adder argument must be an int or float")
        return x + n

    return adder
