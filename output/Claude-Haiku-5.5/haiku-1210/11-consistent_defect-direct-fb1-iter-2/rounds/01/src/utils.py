"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

import math
from collections import Counter


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two int or float values")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list with the items for which condition(item) is True removed.

    Items that meet the criteria are dropped (data cleaning / log filtering);
    all other items are kept in their original order.
    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if not bool(condition(item))]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not a number.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once, keeping original order.

    Works for hashable and unhashable elements. Raises TypeError if data
    is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        result = []
        for item in items:
            occurrences = sum(1 for other in items if other == item)
            if occurrences == 1:
                result.append(item)
        return result


def _map_structure(data, leaf_fn):
    """Apply leaf_fn to every non-container value inside data.

    Lists, tuples and dict values are traversed recursively and rebuilt with
    the same container type. Dict keys are left untouched.
    """
    if isinstance(data, list):
        return [_map_structure(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_structure(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _map_structure(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (only its values are processed), or a single
    value. The returned object has the same kind as the input. Containers are
    traversed, so a container equal to target is not replaced as a whole;
    only leaf values are compared against target.
    """

    def leaf(value):
        return replacement if value == target else value

    return _map_structure(data, leaf)


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping of {old_value: new_value}.

    Replacement is single-pass: mapped values are not mapped again.
    data may be a list, a dict (only its values are processed), or a single
    value. The returned object has the same kind as the input.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old: new}")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _map_structure(data, leaf)
