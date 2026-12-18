"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""

import math
import numbers


def _check_real(value, name):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _values_equal(value, target):
    """Equality check that never raises (falls back to False on failure)."""
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if isinstance(a, float) and math.isnan(a):
        raise ValueError("a must not be NaN")
    if isinstance(b, float) and math.isnan(b):
        raise ValueError("b must not be NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the unique elements of data, keeping the order of first occurrence.

    Hashable items are deduplicated with a set (so 1, 1.0 and True are considered
    duplicates, as in Python equality). Unhashable items are deduplicated by
    equality comparison.

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(_values_equal(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - If data equals target, replacement is returned.
    - A list is returned as a new list with each element processed.
    - A tuple is returned as a new tuple with each element processed.
    - A dict is returned as a new dict with each value processed (keys are kept).
    - Any other value is returned unchanged.
    """
    if _values_equal(data, target):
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


def _map_value(value, mapping):
    """Map a single value (or nested container) through mapping in one pass."""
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
        # Unhashable scalar-like value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    Each element that is a key in mapping is replaced by its mapped value.
    Replacements are not chained (a mapped value is not mapped again).
    - A list is returned as a new list with elements mapped.
    - A tuple is returned as a new tuple with elements mapped.
    - A dict is returned as a new dict with values mapped (keys are kept).
    - A single value is returned mapped if it is a key, otherwise unchanged.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
