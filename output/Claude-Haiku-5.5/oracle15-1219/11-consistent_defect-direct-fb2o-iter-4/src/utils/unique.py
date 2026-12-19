"""Unique element extractor."""


def extract_unique(data):
    """Return the distinct elements of ``data``, keeping the first occurrence
    of each element and preserving the original order.

    Works with hashable and unhashable elements. Equality is used for
    comparison, so duplicates are removed regardless of hashability.
    """
    items = list(data)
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
            if not any(item == existing for existing in result):
                result.append(item)
        return result
