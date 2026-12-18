"""Data processing utilities (Data Processing Module).

Functions:
    compare_numbers(a, b)                  -> -1 / 0 / 1
    filter_data(data, condition)           -> list
    create_adder(n)                        -> callable(x)
    extract_unique(data)                   -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""
import math
import numbers
from collections import Counter
from collections.abc import Mapping


def _is_real_number(value):
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    Items for which the condition returns a falsy value are dropped.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (int, float)):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def add(x):
        return x + n

    add.__name__ = f"add_{n}"
    add.__doc__ = f"Add {n} to the given value."
    return add


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, preserving order.

    Works with unhashable elements as well (falls back to equality comparison).
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [item for item in items if items.count(item) == 1]


def _replace_single(value, target, replacement):
    return replacement if value == target else value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list  -> returns a new list with each element processed
    - tuple -> returns a new tuple with each element processed
    - dict  -> returns a new dict; keys are kept, values are processed
    - other -> returns ``replacement`` if the value equals ``target``, else the value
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
    return _replace_single(data, target, replacement)


def _normalize_mapping(mapping):
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError(
            "mapping must be a dict or an iterable of (old, new) pairs"
        ) from exc


def _map_value(value, table):
    if isinstance(value, list):
        return [_map_value(item, table) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, table) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, table) for key, item in value.items()}
    try:
        if value in table:
            return table[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Apply a batch mapping ``{old: new, ...}`` to ``data``.

    Each element found in the mapping is replaced by its mapped value in a
    single pass (replacements are not chained). The structure of ``data`` is
    preserved:

    - list  -> returns a new list
    - tuple -> returns a new tuple
    - dict  -> returns a new dict; keys are kept, values are processed
    - other -> returns the mapped value if present in the mapping, else the value

    ``mapping`` may be a dict or an iterable of ``(old, new)`` pairs.
    """
    table = _normalize_mapping(mapping)
    return _map_value(data, table)
