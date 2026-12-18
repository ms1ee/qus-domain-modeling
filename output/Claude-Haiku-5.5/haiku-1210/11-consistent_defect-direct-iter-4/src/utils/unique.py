"""Extraction of elements that occur exactly once."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in data, preserving original order.

    Works for hashable and unhashable items. Equality follows Python's == semantics.

    Args:
        data: an iterable of items.

    Returns:
        A new list containing the items that appear exactly once.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable items: count using equality.
        return [
            item
            for item in items
            if sum(1 for other in items if other == item) == 1
        ]
