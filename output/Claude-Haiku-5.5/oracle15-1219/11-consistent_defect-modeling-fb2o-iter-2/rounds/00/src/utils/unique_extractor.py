"""Unique list extractor."""

from collections import Counter

from src.utils._common import ensure_iterable


def extract_unique(data) -> list:
    """Return the elements that occur exactly once, preserving original order."""
    items = ensure_iterable(data, "data")
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements (e.g. lists or dicts): fall back to equality comparison.
        return [
            item
            for item in items
            if sum(1 for other in items if other == item) == 1
        ]
