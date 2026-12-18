"""Unique element extraction."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Elements are compared with Python equality (``==``). Works with hashable and
    unhashable elements. The input is not modified.
    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be an iterable")

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements: equality-based counting.
        return [item for item in items if items.count(item) == 1]
