"""Filtering and unique extraction for data lists."""

from collections.abc import Iterable


def filter_data(data, condition):
    """Return a list of items from data for which condition(item) is truthy.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def extract_unique(data):
    """Return the unique elements of data, keeping first-occurrence order.

    Hashable items are tracked with a set; unhashable items are tracked
    with a linear list. Raises TypeError if data is not iterable.
    """
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")

    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result
