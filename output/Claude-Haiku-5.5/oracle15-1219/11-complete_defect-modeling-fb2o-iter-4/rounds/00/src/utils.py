"""Data processing utilities for the local data processing platform.

Provides the six core data processing functions:
    compare_numbers, filter_data, create_adder, extract_unique,
    recursive_replace, batch_map_replace
"""

import math


def _is_number(value):
    """Return True for int/float values (bool is excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _ensure_sequence(data, param_name):
    """Ensure data is a list or tuple and return it as a list."""
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"'{param_name}' must be a list or tuple, got {type(data).__name__}")
    return list(data)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a number.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two numeric arguments")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if data is not a list/tuple or condition is not callable.
    """
    items = _ensure_sequence(data, "data")
    if not callable(condition):
        raise TypeError("'condition' must be callable")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a number.
    """
    if not _is_number(n):
        raise TypeError("create_adder expects a numeric argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return unique elements of data in first-occurrence order.

    Supports unhashable elements (e.g. lists or dicts) via linear comparison.

    Raises:
        TypeError: if data is not a list/tuple.
    """
    items = _ensure_sequence(data, "data")
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _values_equal(value, target):
    """Safely compare two values for equality."""
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list  -> returns a new list with each element processed
    - tuple -> returns a new tuple with each element processed
    - dict  -> returns a new dict; values are processed, keys are kept as-is
    - other -> returns replacement if equal to target, otherwise the value itself

    Container objects themselves are not compared against target; only
    leaf values are matched. The input is not modified.
    """

    def _replace(value):
        if isinstance(value, list):
            return [_replace(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_replace(item) for item in value)
        if isinstance(value, dict):
            return {key: _replace(val) for key, val in value.items()}
        return replacement if _values_equal(value, target) else value

    return _replace(data)


def _normalize_mapping(mapping):
    """Convert a dict or a sequence of (old, new) pairs into a dict."""
    if isinstance(mapping, dict):
        return dict(mapping)
    if isinstance(mapping, (list, tuple)):
        result = {}
        for pair in mapping:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise TypeError("mapping pairs must be (old, new) two-element sequences")
            result[pair[0]] = pair[1]
        return result
    raise TypeError("'mapping' must be a dict or a sequence of (old, new) pairs")


def batch_map_replace(data, mapping):
    """Batch-map elements of data according to mapping.

    - list  -> returns a new list with each element mapped
    - tuple -> returns a new tuple with each element mapped
    - dict  -> returns a new dict; values are mapped, keys are kept as-is
    - other -> returns mapping[value] if present, otherwise the value itself

    mapping may be a dict {old: new} or a sequence of (old, new) pairs.
    Replacement is single-pass: mapped results are not mapped again.

    Raises:
        TypeError: if mapping is not a dict or a sequence of pairs.
    """
    lookup = _normalize_mapping(mapping)

    def _map_single(value):
        try:
            if value in lookup:
                return lookup[value]
        except TypeError:
            # Unhashable value cannot be a mapping key
            return value
        return value

    def _map(value):
        if isinstance(value, list):
            return [_map(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_map(item) for item in value)
        if isinstance(value, dict):
            return {key: _map(val) for key, val in value.items()}
        return _map_single(value)

    return _map(data)
