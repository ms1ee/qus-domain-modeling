"""Numeric comparison utilities."""


def is_number(value):
    """Return True for int/float values (bool is excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not is_number(a):
        raise TypeError(f"compare_numbers: 'a' must be int or float, got {type(a).__name__}")
    if not is_number(b):
        raise TypeError(f"compare_numbers: 'b' must be int or float, got {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
