"""Unique List Extractor: elements that occur exactly once, order preserved."""

from collections import Counter


def extract_unique(data):
    """Return the elements that appear exactly once in ``data``.

    The original order of the surviving elements is preserved. Duplicated
    elements are removed entirely (not just deduplicated to one copy).
    Unhashable elements are supported through a slower equality-based path.

    Args:
        data: an iterable of items.

    Returns:
        A list of items occurring exactly once.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements present: fall back to equality comparison.
        return [item for item in items if items.count(item) == 1]
