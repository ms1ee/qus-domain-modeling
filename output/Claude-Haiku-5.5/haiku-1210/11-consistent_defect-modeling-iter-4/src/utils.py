"""Data processing utilities.

Provides the Data Processing Module functions:
- compare_numbers: universal numeric comparator returning -1/0/1
- filter_data: condition-based filter over a data list
- create_adder: dynamic adder function generator
- extract_unique: elements occurring exactly once, original order kept
- recursive_replace: recursive element replacement in nested structures
- batch_map_replace: batch mapping/replacement for groups of elements
"""

import math
from collections import Counter
from collections.abc import Mapping
from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_hashable(value):
    """Return True if the value can be used as a dictionary key / set member."""
    try:
        hash(value)
    except TypeError:
        return False
    return True


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable of data items.
        condition: a callable taking one item and returning a truthy value
            when the item meets the criteria.

    Returns:
        A new list with the items that satisfy the condition, in original order.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument.

    Args:
        n: a real number (bool excluded).

    Returns:
        A callable adder(x) returning x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a real numeric argument")

    def adder(x):
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the given value.".format(n)
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once, preserving original order.

    Works for hashable and unhashable elements (equality-based comparison).

    Args:
        data: an iterable of elements.

    Returns:
        A list of the elements appearing exactly once in data.
    """
    items = list(data)
    if all(_is_hashable(item) for item in items):
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    return [
        item
        for item in items
        if sum(1 for other in items if other == item) == 1
    ]


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    Behaviour by input kind:
        - dict: keys are kept, values are processed recursively; a new dict is returned.
        - list / tuple: each element is processed recursively; the same kind is returned.
        - any other value: returned as replacement if it equals target, else unchanged.

    A value that equals target is replaced as a whole before containers are descended.
    The original input is not mutated.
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


def _equals(value, target):
    """Equality check that never raises and always yields a bool."""
    try:
        return bool(value == target)
    except Exception:
        return False


def _normalize_mapping(mapping):
    """Accept a Mapping or an iterable of (old, new) pairs and return a dict."""
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc


def _map_one(value, mapping):
    """Return the mapped value for a single element, or the element itself."""
    if _is_hashable(value) and value in mapping:
        return mapping[value]
    return value


def batch_map_replace(data, mapping):
    """Apply a batch mapping of old -> new values to data.

    Behaviour by input kind:
        - list / tuple: each element is replaced by mapping[element] if present.
        - dict: keys are kept, values are replaced by mapping[value] if present.
        - any other value: replaced by mapping[value] if present, else unchanged.

    Replacement is single-pass: mapped results are not mapped again.

    Args:
        data: a list, a dict or a single value.
        mapping: a dict of {old: new}, or an iterable of (old, new) pairs.

    Returns:
        The same kind of structure as data, with replacements applied.
    """
    table = _normalize_mapping(mapping)
    if isinstance(data, dict):
        return {key: _map_one(value, table) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_one(item, table) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_one(item, table) for item in data)
    return _map_one(data, table)
