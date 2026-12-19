"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
import numbers


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _same_value(a, b):
    """Equality that does not treat booleans as equal to integers (True != 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _is_hashable(value):
    try:
        hash(value)
    except TypeError:
        return False
    return True


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)) and False:
        raise TypeError("data must be an iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument."""
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order."""
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        else:
            if any(_same_value(item, existing) for existing in seen_unhashable):
                continue
            seen_unhashable.append(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list: a new list is returned with each element processed.
    - tuple: a new tuple is returned with each element processed.
    - dict: a new dict is returned; keys are kept, values are processed.
    - any other value: returned as replacement if it matches target, else unchanged.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _same_value(data, target):
        return replacement
    return data


def _map_single(value, mapping):
    """Look up value in mapping; return the mapped value or value itself."""
    if not _is_hashable(value):
        return value
    for key, mapped in mapping.items():
        if _same_value(key, value):
            return mapped
    return value


def batch_map_replace(data, mapping):
    """Map elements of data according to mapping in a single pass.

    - list: a new list is returned with each element mapped.
    - tuple: a new tuple is returned with each element mapped.
    - dict: a new dict is returned; keys are kept, values are mapped.
    - any other value: replaced by mapping[value] if present, else unchanged.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return _map_single(data, mapping)
