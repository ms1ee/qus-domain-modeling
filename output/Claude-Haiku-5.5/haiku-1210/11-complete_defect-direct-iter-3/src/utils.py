"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
Standard library only.
"""

import math
import numbers


def _is_number(value):
    """Return True for real numbers, excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _check_number(value, name):
    if not _is_number(value):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _is_hashable(value):
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _is_equal(a, b):
    """Strict equality: bool is never equal to a non-bool, and errors mean not equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    n must be a real number (not bool). The returned function accepts
    only real numbers and raises TypeError otherwise.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements in order of first occurrence.

    Works with unhashable elements (such as lists or dicts) by falling back
    to equality comparison.
    """
    if data is None or isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        else:
            if any(_is_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a new list with elements processed
    - tuple -> returns a new tuple with elements processed
    - dict  -> returns a new dict with values processed (keys are kept)
    - other -> returns replacement if equal to target, otherwise the value itself

    If a container itself equals target, the whole container is replaced.
    The input data is not modified.
    """
    if _is_equal(data, target):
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


def _lookup_mapping(value, mapping):
    """Return (found, new_value) for a hashable value using strict equality."""
    if not _is_hashable(value):
        return False, value
    if value in mapping:
        for key, new_value in mapping.items():
            if _is_equal(value, key):
                return True, new_value
    return False, value


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    found, new_value = _lookup_mapping(value, mapping)
    return new_value if found else value


def batch_map_replace(data, mapping):
    """Replace elements according to mapping (a dict of old -> new).

    Replacement is single-pass: a replaced value is not mapped again.
    - list  -> returns a new list
    - tuple -> returns a new tuple
    - dict  -> returns a new dict with values processed (keys are kept)
    - other -> returns the mapped value, or the value itself if not in mapping
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
