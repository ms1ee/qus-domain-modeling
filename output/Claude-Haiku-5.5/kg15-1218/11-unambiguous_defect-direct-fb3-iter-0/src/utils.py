"""Data processing utilities.

Provides numeric comparison, conditional filtering, adder generation,
unique extraction, recursive replacement, and batch mapping/replacement.
"""

import math
from numbers import Real


def _check_number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises TypeError if data is not a non-string iterable or condition is not callable.
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function that adds n to its argument."""
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return unique elements of data, keeping first-occurrence order.

    Works for unhashable elements too (falls back to equality comparison).
    Raises TypeError if data is not a non-string iterable.
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            if any(item == existing for existing in result):
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list: returns a new list with elements processed.
    - dict: returns a new dict with values processed (keys unchanged).
    - single value: returned as replacement if equal to target, otherwise unchanged.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if _values_equal(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping dict in a single pass.

    - list: returns a new list with elements mapped.
    - dict: returns a new dict with values mapped (keys unchanged).
    - single value: returns mapping[value] if present, otherwise the value itself.

    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        pass
    return data


def _values_equal(a, b):
    try:
        return type(a) is type(b) and a == b or (
            not isinstance(a, bool) and not isinstance(b, bool) and a == b
        )
    except Exception:
        return False
