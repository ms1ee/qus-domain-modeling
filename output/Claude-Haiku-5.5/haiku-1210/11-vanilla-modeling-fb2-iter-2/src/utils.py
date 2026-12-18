"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(a, b):
    """Equality that does not treat bool and int/float as equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _is_hashable(value):
    """Return True if the value can be used as a dict key / set member."""
    try:
        hash(value)
    except TypeError:
        return False
    return True


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for name, value in (("a", a), ("b", b)):
        if not _is_number(value):
            raise TypeError(
                f"{name} must be a number, got {type(value).__name__}"
            )
        if isinstance(value, float) and math.isnan(value):
            raise ValueError(f"{name} must not be NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list with the items of ``data`` for which ``condition`` is truthy.

    Raises TypeError if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a number.
    """
    if not _is_number(n):
        raise TypeError(f"n must be a number, got {type(n).__name__}")

    def add(x):
        return x + n

    add.__name__ = f"add_{n}"
    add.__doc__ = f"Add {n} to the given value."
    return add


def extract_unique(data):
    """Return the unique elements of ``data`` in order of first occurrence.

    Works with unhashable elements as well (e.g. dicts or lists).
    Raises TypeError if ``data`` is not a list/tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        else:
            if any(_values_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, a tuple, a dict (only its values are processed),
    or a single value. The same kind of structure is returned.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _values_equal(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in batch.

    ``data`` may be a list, a tuple, a dict (only its values are processed),
    or a single value. Elements not present in ``mapping`` are kept unchanged.
    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _map_value(data, mapping)


def _map_value(data, mapping):
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    if _is_hashable(data) and data in mapping:
        return mapping[data]
    return data
