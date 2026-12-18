"""Order-preserving unique element extraction."""

from collections.abc import Iterable


def extract_unique(data):
    """Return a list of unique elements from ``data``.

    The first occurrence of each element is kept and the original order is
    preserved. Unhashable elements (e.g. lists, dicts) are supported and
    compared by equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError(f"data must be iterable, got {type(data).__name__}")

    result = []
    seen_hashable = set()
    unhashable_items = []

    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in unhashable_items):
                continue
            unhashable_items.append(item)
        result.append(item)

    return result
