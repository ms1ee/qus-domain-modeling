"""Order-preserving unique extraction."""

from ._validation import ensure_iterable


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, preserving order.

    Hashable elements are tracked with a set; unhashable elements (such as
    lists or dicts) are tracked by equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    ensure_iterable(data, "data")
    result = []
    seen = set()
    unhashable_seen = []
    for item in data:
        try:
            hash(item)
        except TypeError:
            if any(item == existing for existing in unhashable_seen):
                continue
            unhashable_seen.append(item)
        else:
            if item in seen:
                continue
            seen.add(item)
        result.append(item)
    return result
