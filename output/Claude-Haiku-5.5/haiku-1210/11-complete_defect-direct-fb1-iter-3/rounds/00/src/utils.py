"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import numbers


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _equals(left, right):
    """Equality check that never raises for ordinary Python values."""
    try:
        return bool(left == right)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real number arguments")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable.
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

    Raises TypeError if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each unique element, preserving order.

    Works for hashable and unhashable elements; unhashable elements are compared by equality.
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
            if any(_equals(item, previous) for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - If data equals target, replacement is returned.
    - Lists and tuples have their elements processed and the same kind is returned.
    - Dicts have their values processed (keys are kept) and a dict is returned.
    - Any other value is returned unchanged.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


_NOT_FOUND = object()


def _lookup(value, mapping):
    """Return mapping[value] if value is a key of mapping, otherwise _NOT_FOUND."""
    try:
        if value in mapping:
            return mapping[value]
        return _NOT_FOUND
    except TypeError:
        for key, mapped in mapping.items():
            if _equals(key, value):
                return mapped
        return _NOT_FOUND


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (a dict of old -> new).

    - A value that is a key of mapping is replaced by its mapped value.
    - Lists, tuples and dict values are processed recursively and the same kind is returned.
    - Dict keys are kept unchanged.
    - Other values not present in mapping are returned unchanged.

    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    found = _lookup(data, mapping)
    if found is not _NOT_FOUND:
        return found
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return data
