"""Internal validation helpers shared by the utils modules."""

from collections.abc import Iterable


def is_number(value) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def ensure_number(value, name: str) -> None:
    """Raise TypeError if ``value`` is not an int or float (bool excluded)."""
    if not is_number(value):
        raise TypeError(f"{name} must be a number (int or float), got {type(value).__name__}")


def ensure_iterable(value, name: str) -> None:
    """Raise TypeError if ``value`` is not iterable."""
    if not isinstance(value, Iterable):
        raise TypeError(f"{name} must be iterable, got {type(value).__name__}")
