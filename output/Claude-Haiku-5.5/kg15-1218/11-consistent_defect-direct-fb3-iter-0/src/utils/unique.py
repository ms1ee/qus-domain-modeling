"""Unique list extractor (order-preserving deduplication)."""


def extract_unique(data):
    """Return the distinct elements of ``data`` in their original order.

    The first occurrence of each element is kept; later duplicates are dropped.
    Elements are compared by value (``==``). Works for hashable and unhashable
    elements alike. The input is not modified.

    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result
