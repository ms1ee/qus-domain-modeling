"""Unique List Extractor: deduplicates data while preserving original order."""


def extract_unique(data):
    """Return the distinct elements of ``data``, keeping first-occurrence order.

    Each distinct value appears exactly once in the result. For example,
    ``['a', 'b', 'a', 'c']`` becomes ``['a', 'b', 'c']``. Unhashable elements
    are supported through an equality-based path.

    Args:
        data: an iterable of items.

    Returns:
        A new list of the distinct items in their original relative order.
    """
    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result
