"""Unique list extractor."""

from collections import Counter


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping order.

    Elements are compared by value (``==``). Works for hashable and
    unhashable elements alike. The input is not modified.

    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements present: fall back to equality-based counting.
        result = []
        for item in items:
            occurrences = 0
            for other in items:
                if other == item:
                    occurrences += 1
                    if occurrences > 1:
                        break
            if occurrences == 1:
                result.append(item)
        return result
