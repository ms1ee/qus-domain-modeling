"""Conditional filter for data lists."""

from collections.abc import Iterable


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not isinstance(data, Iterable) or isinstance(data, (str, bytes, dict)):
        raise TypeError("data must be a non-string, non-mapping iterable")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]
