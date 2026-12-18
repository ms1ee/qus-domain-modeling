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
from collections.abc import Callable, Iterable, Mapping


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _safe_equal(a, b):
    """Equality check that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _map_structure(data, fn):
    """Apply ``fn`` to the direct children of a container, keeping its kind.

    Lists and tuples are processed element-wise, and dicts are processed
    value-wise (keys are left untouched). Any other value is returned as is.
    """
    if isinstance(data, list):
        return [fn(item) for item in data]
    if isinstance(data, tuple):
        return tuple(fn(item) for item in data)
    if isinstance(data, dict):
        return {key: fn(value) for key, value in data.items()}
    return data


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real number arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number (booleans excluded).
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order.

    Works for hashable and unhashable elements alike.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")

    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if not any(_safe_equal(item, existing) for existing in result):
                result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a tuple, a dict (only its values are processed),
    or a single value. The return value has the same kind as ``data``.
    """
    if _safe_equal(data, target):
        return replacement
    return _map_structure(
        data, lambda item: recursive_replace(item, target, replacement)
    )


def _lookup(value, mapping):
    """Return ``(found, new_value)`` for ``value`` looked up in ``mapping``."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return False, None


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` (old value -> new value).

    Each element is replaced at most once (no chained replacement). Lists,
    tuples and dict values are processed recursively, and the return value
    has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def _batch(value):
        found, new_value = _lookup(value, mapping)
        if found:
            return new_value
        return _map_structure(value, _batch)

    return _batch(data)
