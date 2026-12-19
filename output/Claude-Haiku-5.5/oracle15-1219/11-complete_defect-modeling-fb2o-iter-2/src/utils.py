"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _matches(value, target):
    """Equality check that does not treat bool and int/float as equal."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric arguments and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires numeric arguments")
    if math.isnan(a) or math.isnan(b):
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
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function add(x) that returns x + n.

    Raises TypeError if n or the argument passed to the returned function is not numeric.
    """
    if not _is_number(n):
        raise TypeError("n must be numeric")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be numeric")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return a list of unique elements in order of first occurrence.

    Works with hashable and unhashable elements; equality (==) defines uniqueness.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    unhashable = []
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if any(_matches(item, existing) for existing in unhashable):
                continue
            unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, tuple, dict (values are processed, keys are kept) or a single value.
    The same kind of structure is returned. A nested element equal to target is replaced
    as a whole, and the replacement itself is not traversed.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping {old: new}.

    data may be a list, tuple, dict (values are processed, keys are kept) or a single value.
    Every element found as a key in mapping is replaced by its mapped value, including
    elements nested inside lists, tuples and dicts. The same kind of structure is returned.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        pass
    return data
