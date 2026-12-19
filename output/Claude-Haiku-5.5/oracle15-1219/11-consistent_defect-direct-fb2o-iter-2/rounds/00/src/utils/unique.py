"""Unique list extractor."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once, preserving original order.

    Works with hashable and unhashable elements. Duplicated elements are
    removed entirely (only items occurring once are kept).

    Args:
        data: an iterable of items (e.g. a list).

    Returns:
        A new list of elements that appear exactly once in ``data``.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [
            item
            for item in items
            if sum(1 for other in items if other == item) == 1
        ]
