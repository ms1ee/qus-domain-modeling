"""Unique list extractor."""

from collections import Counter


def _key(item):
    """Identity key that distinguishes values of different types (e.g. 1, True, 1.0)."""
    return (type(item), item)


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping order.

    Elements are compared by type and value, so ``1``, ``1.0`` and ``True``
    are treated as different elements. Works for unhashable elements too.
    The input is not modified.

    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        keys = [_key(item) for item in items]
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]
    except TypeError:
        # Unhashable elements present: fall back to type-aware equality counting.
        def same(a, b):
            return type(a) is type(b) and a == b

        result = []
        for item in items:
            occurrences = 0
            for other in items:
                if same(other, item):
                    occurrences += 1
                    if occurrences > 1:
                        break
            if occurrences == 1:
                result.append(item)
        return result
