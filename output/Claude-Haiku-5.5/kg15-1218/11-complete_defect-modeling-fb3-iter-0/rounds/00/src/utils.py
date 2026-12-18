"""Data processing utilities.

Provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch
mapping/replacement.
"""

import math
from numbers import Real


def _check_number(value, name):
    """Ensure value is a real number (bool excluded) and not NaN."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def _values_equal(a, b):
    """Equality check that never raises; returns False on failure."""
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive
        return False


def _transform(data, fn):
    """Apply fn to every scalar leaf of data.

    Lists and tuples are rebuilt with the same type, dicts keep their keys
    and have their values processed, and any other value is passed to fn.
    """
    if isinstance(data, dict):
        return {key: _transform(value, fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, fn) for item in data)
    return fn(data)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.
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
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number, ValueError if n is NaN.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works with hashable and unhashable elements. Raises TypeError if data
    is not iterable.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a tuple, a dict (its values are processed, keys are
    kept) or a single value. The returned object has the same kind as data.
    Containers are traversed; the replacement is not traversed further.
    """
    def replace_leaf(value):
        if _values_equal(value, target):
            return replacement
        return value

    return _transform(data, replace_leaf)


def batch_map_replace(data, mapping):
    """Replace each element found as a key in mapping with its mapped value.

    data may be a list, a tuple, a dict (its values are processed, keys are
    kept) or a single value. The returned object has the same kind as data.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def map_leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key; fall back to equality.
            for key, mapped in mapping.items():
                if _values_equal(value, key):
                    return mapped
        return value

    return _transform(data, map_leaf)
