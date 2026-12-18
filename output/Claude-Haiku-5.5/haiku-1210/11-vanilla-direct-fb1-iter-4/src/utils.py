"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, and recursive / batch replacement helpers.
"""

import math
import numbers


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    for name, value in (("a", a), ("b", b)):
        if not _is_real_number(value):
            raise TypeError(f"argument '{name}' must be a real number, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError(f"argument '{name}' must not be NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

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
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works for both hashable and unhashable elements.

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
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


def _walk(data, leaf_fn):
    """Apply leaf_fn to every non-container value inside data.

    Lists, tuples and dict values are traversed recursively and the same
    container kind is returned. Dict keys are left unchanged.
    """
    if isinstance(data, list):
        return [_walk(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_walk(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _walk(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def _values_equal(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every value equal to target with replacement.

    data may be a list, a dict (its values are processed), a tuple, or a single
    value. The same kind of structure is returned.
    """
    return _walk(data, lambda value: replacement if _values_equal(value, target) else value)


def batch_map_replace(data, mapping):
    """Replace values found as keys in mapping with their mapped values.

    data may be a list, a dict (its values are processed), a tuple, or a single
    value. The same kind of structure is returned.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping.
            pass
        return value

    return _walk(data, leaf)
