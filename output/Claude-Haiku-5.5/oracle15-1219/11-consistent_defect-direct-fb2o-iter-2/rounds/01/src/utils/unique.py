"""Unique list extractor (data deduplication)."""


def extract_unique(data):
    """Return the distinct elements of ``data``, preserving first-occurrence order.

    Each distinct value appears exactly once in the result; later duplicates
    are dropped. Works with hashable and unhashable elements.

    Args:
        data: an iterable of items (e.g. a list).

    Returns:
        A new list of distinct elements in their original first-occurrence order.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    try:
        seen = set()
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Unhashable elements: fall back to equality-based comparison.
        result = []
        for item in items:
            if not any(item == kept for kept in result):
                result.append(item)
        return result
