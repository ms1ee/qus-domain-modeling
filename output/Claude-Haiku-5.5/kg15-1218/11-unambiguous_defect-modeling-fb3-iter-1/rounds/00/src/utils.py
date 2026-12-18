"""Data processing utilities for the localized data processing platform.

Public API:
    compare_numbers(a, b)                -> int  (-1, 0 or 1)
    filter_data(data, condition)         -> list
    create_adder(n)                      -> callable(x)
    extract_unique(data)                 -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections.abc import Iterable, Mapping


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _ensure_iterable(data, name="data"):
    """Raise TypeError unless data is a non-string iterable."""
    if data is None or isinstance(data, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two int or float values")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    _ensure_iterable(data)
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the unique elements of data, preserving first-occurrence order.

    Works for hashable and unhashable elements; equality is used for unhashable items.
    """
    _ensure_iterable(data)
    seen = set()
    result = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _transform(value, matcher):
    """Recursively apply matcher to value.

    matcher(v) returns (matched, new_value). Matched values are replaced without
    further descent; lists, tuples and dict values are processed recursively and
    the same container kind is returned.
    """
    matched, new_value = matcher(value)
    if matched:
        return new_value
    if isinstance(value, list):
        return [_transform(item, matcher) for item in value]
    if isinstance(value, tuple):
        return tuple(_transform(item, matcher) for item in value)
    if isinstance(value, dict):
        return {key: _transform(item, matcher) for key, item in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (its values are processed, keys are kept), or a
    single value. The same kind of object is returned; the input is not modified.
    """
    def matcher(value):
        try:
            is_match = bool(value == target)
        except Exception:
            is_match = False
        return (True, replacement) if is_match else (False, None)

    return _transform(data, matcher)


def batch_map_replace(data, mapping):
    """Replace elements of data using a mapping of old -> new values in a single pass.

    data may be a list, a dict (its values are processed, keys are kept), or a
    single value. Replacements are not chained. The same kind of object is returned.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def matcher(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping.
            pass
        return False, None

    return _transform(data, matcher)
