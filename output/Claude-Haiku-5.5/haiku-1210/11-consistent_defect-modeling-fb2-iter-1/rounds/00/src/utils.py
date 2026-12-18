"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
import numbers
from collections import Counter
from collections.abc import Mapping


def _ensure_real(value, name):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _safe_equal(a, b):
    """Equality check that never raises."""
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which ``condition(item)`` is truthy.

    The original input is not modified. Raises TypeError if condition is not callable
    or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if n is not a real number.
    """
    _ensure_real(n, "n")

    def add(x):
        return x + n

    add.__name__ = f"add_{n}"
    return add


def extract_unique(data):
    """Return the elements that occur exactly once in data, preserving original order.

    Works for hashable and unhashable elements.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [
            item
            for item in items
            if sum(1 for other in items if _safe_equal(other, item)) == 1
        ]


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - A list, tuple or dict is traversed recursively and a new object of the same kind
      is returned. For dicts, only values are processed; keys are kept unchanged.
    - A single value is returned as ``replacement`` if equal to ``target``, otherwise
      returned unchanged.
    The replacement itself is not traversed again.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


class _Mapper:
    """Single-pass element mapper supporting hashable and unhashable keys."""

    def __init__(self, pairs):
        self._hashable = {}
        self._unhashable = []
        for old, new in pairs:
            try:
                hash(old)
            except TypeError:
                self._unhashable.append((old, new))
            else:
                self._hashable[old] = new

    def lookup(self, item):
        try:
            if item in self._hashable:
                return True, self._hashable[item]
        except TypeError:
            pass
        for old, new in self._unhashable:
            if _safe_equal(old, item):
                return True, new
        return False, None


def _build_pairs(mapping):
    if isinstance(mapping, Mapping):
        return list(mapping.items())
    try:
        iterator = iter(mapping)
    except TypeError:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")
    pairs = []
    for pair in iterator:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("each mapping entry must be an (old, new) pair")
        pairs.append((pair[0], pair[1]))
    return pairs


def _map_value(item, mapper):
    found, value = mapper.lookup(item)
    if found:
        return value
    if isinstance(item, list):
        return [_map_value(sub, mapper) for sub in item]
    if isinstance(item, tuple):
        return tuple(_map_value(sub, mapper) for sub in item)
    if isinstance(item, dict):
        return {key: _map_value(sub, mapper) for key, sub in item.items()}
    return item


def batch_map_replace(data, mapping):
    """Replace many elements at once according to ``mapping``.

    ``mapping`` is a dict or an iterable of (old, new) pairs. Replacement is single-pass:
    a replaced value is never mapped again. Lists, tuples and dicts (values only) are
    processed recursively and returned as the same kind; a single value is mapped directly.
    """
    mapper = _Mapper(_build_pairs(mapping))
    return _map_value(data, mapper)
