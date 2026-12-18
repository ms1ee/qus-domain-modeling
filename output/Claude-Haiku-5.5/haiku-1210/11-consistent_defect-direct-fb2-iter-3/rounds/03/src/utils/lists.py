"""Unique element extraction."""


def extract_unique(data):
    """Return the unique elements of ``data``, keeping the first occurrence of each
    value and the original order.

    Elements are compared with Python equality (``==``). Works with hashable and
    unhashable elements. The input is not modified.
    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be an iterable")

    result = []
    seen_hashable = set()
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality-based membership.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result
