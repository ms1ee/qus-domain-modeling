"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(item, target):
    """Equality check for scalar items that never raises on odd types."""
    try:
        return bool(item == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable, or data is not a non-string iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a non-string iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be an int or float")
        return x + n

    adder.__name__ = "add_{}".format(n)
    return adder


def extract_unique(data):
    """Return a list of unique elements preserving first-occurrence order.

    Hashable items are deduplicated via a set; unhashable items (e.g. lists,
    dicts) are deduplicated via equality comparison.
    """
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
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

    - list: a new list is returned with each element processed.
    - tuple: a new tuple is returned with each element processed.
    - dict: a new dict is returned; values are processed, keys are kept as-is.
    - any other value: replacement is returned if it equals target, otherwise the value.

    The original data structure is not modified.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return replacement if _values_equal(data, target) else data


def _lookup(value, mapping):
    """Return (found, mapped_value) for a scalar value against mapping keys."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value: fall back to equality comparison against keys.
        for key, mapped in mapping.items():
            if _values_equal(key, value):
                return True, mapped
    return False, value


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    _, result = _lookup(data, mapping)
    return result


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    Every element found as a key in mapping is replaced by its mapped value.
    Mapped values are not re-mapped (no chaining), so all replacements are
    applied simultaneously.

    - list / tuple: returns the same kind with each element processed.
    - dict: returns a new dict whose values are processed; keys are kept.
    - single value: returns the mapped value, or the value itself if unmapped.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)
