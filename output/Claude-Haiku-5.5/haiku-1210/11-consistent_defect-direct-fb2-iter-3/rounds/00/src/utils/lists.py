"""Unique element extraction."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Works with hashable and unhashable elements. The input is not modified.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements: equality-based counting.
        return [item for item in items if items.count(item) == 1]
