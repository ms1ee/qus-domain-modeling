"""Order-preserving unique element extraction."""


def extract_unique(data):
    """Return a new list with duplicates removed, keeping first-occurrence order.

    Works with unhashable elements (e.g. lists, dicts) via equality comparison.
    Raises TypeError if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"extract_unique: 'data' must be a list or tuple, got {type(data).__name__}")

    result = []
    seen_hashable = set()
    seen_unhashable = []

    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            if any(item == existing for existing in seen_unhashable):
                continue
            seen_unhashable.append(item)
            result.append(item)
    return result
