"""Unique element extractor."""

from collections import Counter


def extract_unique(data):
    """Return elements that occur exactly once in data, preserving original order.

    Works for hashable and unhashable elements.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements: use equality comparison.
        return [
            item
            for i, item in enumerate(items)
            if sum(1 for other in items if other == item) == 1
        ]
