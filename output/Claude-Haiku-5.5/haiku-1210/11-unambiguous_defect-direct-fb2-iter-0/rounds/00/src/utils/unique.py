"""Unique element extraction."""


def extract_unique(data):
    """Return a list of the unique elements of ``data``.

    The first occurrence of each element determines its position, so the
    original order is preserved. Hashable items use a set for fast lookup;
    unhashable items (e.g. lists, dicts) fall back to equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            hash(item)
        except TypeError:
            if item not in result:
                result.append(item)
            continue
        if item not in seen_hashable:
            seen_hashable.add(item)
            result.append(item)
    return result
