"""Unique List Extractor."""


def extract_unique(data):
    """Return unique elements of ``data`` in order of first occurrence.

    Works with hashable and unhashable elements. Raises TypeError if
    ``data`` is not iterable.
    """
    if data is None or isinstance(data, (int, float, bool)):
        raise TypeError("data must be an iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to linear equality check.
            if item in result:
                continue
        result.append(item)
    return result
