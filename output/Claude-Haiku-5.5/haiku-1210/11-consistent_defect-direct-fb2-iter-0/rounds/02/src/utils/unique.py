"""Extraction of unique elements (deduplication) while preserving order."""


def extract_unique(data):
    """Return a new list with duplicate elements removed.

    Each distinct element appears once in the result, at the position of its
    first occurrence in ``data``, so the original order is preserved. Works for
    hashable and unhashable elements. The input is not modified.
    """
    items = list(data)
    try:
        return list(dict.fromkeys(items))
    except TypeError:
        # Unhashable elements (e.g. lists or dicts): fall back to equality checks.
        result = []
        for item in items:
            if not any(item == existing for existing in result):
                result.append(item)
        return result
