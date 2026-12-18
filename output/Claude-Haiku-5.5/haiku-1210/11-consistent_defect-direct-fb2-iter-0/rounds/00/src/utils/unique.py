"""Extraction of elements that occur exactly once."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, preserving original order.

    Works for hashable and unhashable elements. The input is not modified.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements (e.g. lists or dicts): fall back to equality counting.
        return [
            item
            for item in items
            if sum(1 for other in items if other == item) == 1
        ]
