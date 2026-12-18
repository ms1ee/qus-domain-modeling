"""Unique element extraction."""

from collections import Counter


def _same(a, b):
    """Two elements are the same only if they have the same type and equal values."""
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Elements of different types are treated as different (e.g. ``1``, ``1.0`` and
    ``True`` are three distinct elements). Works with hashable and unhashable
    elements. The input is not modified.
    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be an iterable")

    try:
        keys = [(type(item), item) for item in items]
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]
    except TypeError:
        # Fallback for unhashable elements: type-aware equality-based counting.
        result = []
        for i, item in enumerate(items):
            occurrences = sum(1 for other in items if _same(item, other))
            if occurrences == 1:
                result.append(item)
        return result
