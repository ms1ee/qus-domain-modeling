"""Unique element extraction."""

from typing import Any, List


def extract_unique(data) -> List[Any]:
    """Return unique elements of data, keeping first-occurrence order.

    Works with unhashable elements (e.g. lists or dicts) using equality comparison.
    Raises TypeError if data is not iterable or is a str/bytes object.
    """
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a non-string iterable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be iterable") from None

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == seen for seen in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result
