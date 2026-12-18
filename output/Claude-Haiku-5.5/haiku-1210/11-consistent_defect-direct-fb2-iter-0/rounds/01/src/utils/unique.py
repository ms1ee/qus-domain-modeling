"""Extraction of elements that occur exactly once."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, preserving original order.

    Elements are compared by type and value, so values that are equal in Python
    but have different types (e.g. ``1``, ``1.0`` and ``True``) are not treated
    as duplicates of each other. Works for hashable and unhashable elements.
    The input is not modified.
    """
    items = list(data)
    try:
        keys = [(type(item), item) for item in items]
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]
    except TypeError:
        # Unhashable elements (e.g. lists or dicts): fall back to type-aware equality counting.
        occurrences = [
            sum(1 for other in items if type(other) is type(item) and other == item)
            for item in items
        ]
        return [item for item, count in zip(items, occurrences) if count == 1]
