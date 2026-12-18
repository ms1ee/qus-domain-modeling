"""Data processing utilities.

Provides the core data processing operations of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections.abc import Iterable


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not
    a non-string iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number. The returned function
    raises TypeError if its argument is not a real number.
    """
    if not _is_number(n):
        raise TypeError("addend must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("value to add must be a real number")
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.addend = n
    return adder


def extract_unique(data):
    """Return a list of the unique elements of ``data`` in first-occurrence order.

    Works for hashable and unhashable elements alike.
    Raises TypeError if ``data`` is not a non-string iterable.
    """
    if data is None or isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")

    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to linear equality check.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _transform(data, leaf_fn):
    """Recursively rebuild a nested structure, applying ``leaf_fn`` to leaves.

    Lists and tuples keep their container type; dict values are processed
    while keys are kept unchanged.
    """
    if isinstance(data, list):
        return [_transform(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def _same_value(value, target):
    """Equality check that does not treat booleans as integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed), a tuple,
    or a single value. The same kind of object is returned. The input is
    not modified.
    """

    def leaf(value):
        return replacement if _same_value(value, target) else value

    return _transform(data, leaf)


def batch_map_replace(data, mapping):
    """Replace elements found as keys in ``mapping`` with their mapped values.

    ``mapping`` must be a dict. ``data`` may be a list, a dict (only its values
    are processed), a tuple, or a single value. The same kind of object is
    returned. Unhashable elements are left unchanged. The input is not modified.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            pass
        return value

    return _transform(data, leaf)
