"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
from numbers import Real


def _check_real(value, name):
    """Ensure value is a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument."""
    _check_real(n, "n")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return unique elements of data in order of first occurrence.

    Works for hashable and unhashable elements alike.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def _safe_equal(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a tuple, a dict (values are processed, keys are kept),
    or a single value. The returned object has the same kind as the input.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(v, target, replacement) for v in data)
    return data


def _lookup(value, mapping):
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return False, value


def batch_map_replace(data, mapping):
    """Replace elements according to mapping in a single pass.

    Every leaf value found in mapping is replaced by mapping[value]. Replacements
    are not chained (a replacement value is never looked up again). data may be
    a list, a tuple, a dict (values are processed, keys are kept), or a single
    value. The returned object has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    if isinstance(data, dict):
        return {k: batch_map_replace(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [batch_map_replace(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(batch_map_replace(v, mapping) for v in data)
    found, new_value = _lookup(data, mapping)
    return new_value if found else data
