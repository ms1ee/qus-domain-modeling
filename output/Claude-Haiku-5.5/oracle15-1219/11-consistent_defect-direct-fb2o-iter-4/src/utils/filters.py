"""Conditional filter for data lists."""

from collections.abc import Iterable


def filter_data(data, condition):
    """Return a new list containing only items for which ``condition(item)`` is truthy.

    The original input is not modified. Raises TypeError if ``data`` is not
    iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]
