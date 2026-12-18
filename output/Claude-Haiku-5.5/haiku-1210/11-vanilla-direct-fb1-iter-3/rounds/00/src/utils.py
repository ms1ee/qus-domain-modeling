"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers


def _check_number(value, name):
    if not isinstance(value, numbers.Real) or isinstance(value, bool):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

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
    """Return a new list containing only items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function that adds the fixed number n to its argument."""
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return unique elements in order of first occurrence.

    Works for hashable and unhashable elements alike.
    """
    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _safe_equal(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def _replace_nested(value, target, replacement):
    if _safe_equal(value, target):
        return replacement
    if isinstance(value, dict):
        return {k: _replace_nested(v, target, replacement) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace_nested(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace_nested(v, target, replacement) for v in value)
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (only values are processed, keys are kept),
    or a single value. The return value has the same kind as the input.
    """
    if isinstance(data, dict):
        return {k: _replace_nested(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [_replace_nested(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(_replace_nested(v, target, replacement) for v in data)
    return _replace_nested(data, target, replacement)


def _map_leaf(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable leaf: search by equality.
        for key, new in mapping.items():
            if _safe_equal(value, key):
                return new
    return value


def _batch_map_nested(value, mapping):
    if isinstance(value, dict):
        return {k: _batch_map_nested(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_batch_map_nested(v, mapping) for v in value]
    if isinstance(value, tuple):
        return tuple(_batch_map_nested(v, mapping) for v in value)
    return _map_leaf(value, mapping)


def batch_map_replace(data, mapping):
    """Replace elements in data according to mapping (a dict of old -> new).

    Replacement is applied in a single pass (no chained replacement).
    data may be a list, a dict (only values are processed, keys are kept),
    or a single value. The return value has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        mapping = dict(mapping)
    if isinstance(data, dict):
        return {k: _batch_map_nested(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_batch_map_nested(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(_batch_map_nested(v, mapping) for v in data)
    return _batch_map_nested(data, mapping)
