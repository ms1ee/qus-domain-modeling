"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement, and batch mapping/replacement.
"""

import numbers
from collections import Counter


def _ensure_real(value, name):
    """Raise TypeError if value is not a real (non-bool) number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _same(a, b):
    """Equality that does not treat bool and int/float as equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function that adds the fixed number n to its argument.

    Raises TypeError if n is not a real number.
    """
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return elements that occur exactly once in data, preserving original order."""
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements (e.g. lists, dicts).
        result = []
        for item in items:
            occurrences = 0
            for other in items:
                if _same(item, other):
                    occurrences += 1
                    if occurrences > 1:
                        break
            if occurrences == 1:
                result.append(item)
        return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, tuple, dict (values are processed, keys are kept),
    or a single value. The returned object has the same kind as data.
    """
    if _same(data, target):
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


def _lookup(value, mapping):
    """Return mapping[value] if value is a key in mapping, otherwise value."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a key.
        pass
    return value


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(val, mapping) for key, val in value.items()}
    return _lookup(value, mapping)


def batch_map_replace(data, mapping):
    """Batch-map elements of data according to mapping (old -> new).

    data may be a list, tuple, dict (values are processed, keys are kept),
    or a single value. Elements found as keys in mapping are replaced by
    their mapped values; nested containers are processed recursively.
    The returned object has the same kind as data.

    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
