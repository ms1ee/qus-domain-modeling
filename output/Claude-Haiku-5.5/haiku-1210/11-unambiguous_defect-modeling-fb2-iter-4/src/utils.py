"""Data processing utilities.

Exposed functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(a: Any, b: Any) -> bool:
    """Type-aware equality: bools only equal bools, so True != 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for label, value in (("a", a), ("b", b)):
        if not _is_number(value):
            raise TypeError(f"{label} must be a number, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError(f"{label} must not be NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if data is not a list/tuple or condition is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument."""
    if not _is_number(n):
        raise TypeError(f"n must be a number, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"x must be a number, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Hashable items are tracked with a (type, value) key so that 1, 1.0 and True
    are kept as distinct values. Unhashable items fall back to linear comparison.
    Raises TypeError if data is not a list/tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")
    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            key = (type(item), item)
            hash(key)
        except TypeError:
            if any(_values_equal(item, existing) for existing in result):
                continue
            result.append(item)
            continue
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    Lists, tuples and dict values are processed recursively; dict keys are kept.
    The returned object has the same kind as the input.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping: Dict[Any, Any]):
    """Replace elements found in ``mapping`` with their mapped values.

    Each element is replaced at most once (no chained replacement). Lists,
    tuples and dict values are processed recursively; dict keys are kept.
    The returned object has the same kind as the input.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")

    def _lookup(value):
        for key, new_value in mapping.items():
            if _values_equal(value, key):
                return True, new_value
        return False, value

    def _apply(value):
        found, new_value = _lookup(value)
        if found:
            return new_value
        if isinstance(value, list):
            return [_apply(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_apply(item) for item in value)
        if isinstance(value, dict):
            return {key: _apply(item) for key, item in value.items()}
        return value

    return _apply(data)
