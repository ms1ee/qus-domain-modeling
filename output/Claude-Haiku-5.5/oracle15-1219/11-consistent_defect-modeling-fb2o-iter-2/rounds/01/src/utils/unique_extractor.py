"""Unique list extractor.

Removes duplicate elements from the input while keeping the first occurrence
of each distinct element, in the original order. Suitable for deduplicating
logs, user IDs and similar data.
"""

from src.utils._common import ensure_iterable


def extract_unique(data) -> list:
    """Return the distinct elements of ``data`` in order of first appearance.

    Example: ``extract_unique(['a', 'b', 'a', 'c'])`` returns ``['a', 'b', 'c']``.
    Works for unhashable elements (e.g. lists or dicts) via equality comparison.
    """
    items = ensure_iterable(data, "data")
    try:
        seen = set()
        result = []
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Unhashable elements: fall back to equality-based deduplication.
        result = []
        for item in items:
            if not any(item == kept for kept in result):
                result.append(item)
        return result
