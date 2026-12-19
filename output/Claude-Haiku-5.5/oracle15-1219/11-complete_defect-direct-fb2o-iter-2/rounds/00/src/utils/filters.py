"""Conditional filtering."""

from typing import Callable, Iterable

from ._validation import ensure_iterable


def filter_data(data: Iterable, condition: Callable) -> list:
    """Return a new list with the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    ensure_iterable(data, "data")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]
