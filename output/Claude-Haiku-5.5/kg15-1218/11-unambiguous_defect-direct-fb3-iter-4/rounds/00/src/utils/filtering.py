"""Conditional filtering of data lists."""

from collections.abc import Iterable


def filter_data(data, condition):
    """Return a list of the items in ``data`` for which ``condition(item)`` is truthy.

    The original order of items is preserved.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError(f"data must be iterable, got {type(data).__name__}")
    return [item for item in data if condition(item)]
