"""Unique element extractor."""

from collections import Counter


def extract_unique(data):
    """Return elements that occur exactly once in ``data``, preserving order.

    Works with hashable and unhashable elements. Duplicates are removed
    entirely (an element appearing twice or more is excluded).
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        occurrences = [sum(1 for other in items if other == item) for item in items]
        return [item for item, count in zip(items, occurrences) if count == 1]
