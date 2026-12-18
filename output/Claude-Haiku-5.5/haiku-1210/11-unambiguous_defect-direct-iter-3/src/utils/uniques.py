"""Unique element extraction preserving first-occurrence order."""


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Hashable items are deduplicated via a set; unhashable items (e.g. lists, dicts)
    are deduplicated by equality comparison.

    Args:
        data: an iterable of items.

    Returns:
        A new list with duplicates removed.

    Raises:
        TypeError: if data is not iterable.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            hash(item)
        except TypeError:
            if item not in result:
                result.append(item)
            continue
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
