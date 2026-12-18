"""Core data processing utilities.

Functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections.abc import Iterable
from numbers import Real
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_plain_iterable(data: Any) -> bool:
    """Return True for iterables that are not text or bytes."""
    return isinstance(data, Iterable) and not isinstance(data, (str, bytes, bytearray))


def _values_equal(a: Any, b: Any) -> bool:
    """Equality that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input (booleans are rejected)
    and ValueError for NaN values.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list with the items of ``data`` for which ``condition`` is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not _is_plain_iterable(data):
        raise TypeError("data must be an iterable (not str or bytes)")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the argument."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, preserving order.

    Hashable elements are tracked in a set; unhashable elements (e.g. lists,
    dicts) are tracked with a linear equality check.
    """
    if not _is_plain_iterable(data):
        raise TypeError("data must be an iterable (not str or bytes)")

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []

    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_values_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)

    return result


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` inside nested data.

    - If a value equals ``target`` it is replaced by ``replacement``.
    - Lists and tuples are processed element by element and returned as the same kind.
    - Dicts are processed by value (keys are left unchanged) and returned as dicts.
    - Any other value is returned unchanged.

    Equality follows Python's ``==`` semantics.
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
    """Map every scalar value found in ``data`` through ``mapping``.

    - A value present as a key in ``mapping`` is replaced by its mapped value.
    - Lists and tuples are processed element by element and returned as the same kind.
    - Dicts are processed by value (keys are left unchanged) and returned as dicts.
    - Values without a mapping entry are returned unchanged.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping: Dict[Any, Any]):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar-like object: cannot be a mapping key.
        pass
    return value
