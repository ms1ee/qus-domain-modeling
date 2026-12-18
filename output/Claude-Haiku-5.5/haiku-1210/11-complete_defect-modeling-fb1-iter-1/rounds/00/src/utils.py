"""Core data processing utilities.

Provides the six data processing operations described in the PRD:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections.abc import Iterable


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_iterable_collection(value):
    """Return True for non-string, non-bytes, non-None iterables."""
    return value is not None and not isinstance(value, (str, bytes)) and isinstance(value, Iterable)


def _same_value(data, target):
    """Equality check for leaf values that avoids treating bool and int as equal."""
    if isinstance(data, bool) != isinstance(target, bool):
        return False
    try:
        return bool(data == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not _is_iterable_collection(data):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be a real number")
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the given number.".format(n)
    return adder


def extract_unique(data):
    """Return unique elements of data in order of first occurrence.

    Works for hashable and unhashable elements alike.
    """
    if not _is_iterable_collection(data):
        raise TypeError("data must be a non-string iterable")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every leaf equal to target with replacement, recursing into nested structures.

    For dicts only the values are processed; keys are kept unchanged.
    The return value has the same container kind as the input.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return replacement if _same_value(data, target) else data


def _map_value(value, mapping):
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable leaf cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (old -> new) in one pass.

    data may be a list, a dict (only values are processed) or a single value.
    The return value has the same container kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of old -> new values")
    return _map_value(data, mapping)
