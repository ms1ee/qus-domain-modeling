"""Data processing utilities.

Provides the functional building blocks of the data processing module:

* compare_numbers       - universal numeric comparator returning -1/0/1
* filter_data           - keep the items for which a condition returns True
* create_adder          - build an addition function from a fixed number
* extract_unique        - elements occurring exactly once, original order kept
* recursive_replace     - replace an element inside nested structures
* batch_map_replace     - apply one or more mapping groups to data
"""

import math
from collections import Counter
from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which ``condition`` is truthy.

    Items that fail the condition are dropped. The input is not modified.

    Raises:
        TypeError: if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number, or if the returned
            function is called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a real numeric parameter")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder requires a real numeric argument")
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the given number.".format(n)
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping order.

    ``data`` may be any iterable (list, tuple, set, generator, string, ...).
    Works for hashable and unhashable elements alike. An empty input yields
    an empty list.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("extract_unique requires an iterable")
    try:
        counts = Counter(items)
        return [x for x in items if counts[x] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        occurrences = [sum(1 for other in items if other == x) for x in items]
        return [x for x, count in zip(items, occurrences) if count == 1]


def _matches(value, target):
    """Equality check used by replacement; keeps booleans distinct from ints."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _replace_recursive(value, target, replacement):
    if _matches(value, target):
        return replacement
    if isinstance(value, list):
        return [_replace_recursive(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace_recursive(v, target, replacement) for v in value)
    if isinstance(value, dict):
        # Only dict values are processed; keys are left untouched.
        return {k: _replace_recursive(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace ``target`` with ``replacement`` in nested data.

    ``data`` may be a list, a tuple, a dict (values are processed, keys are
    not) or a single value. The same kind of object is returned. The input
    is not modified, new containers are built where needed.
    """
    return _replace_recursive(data, target, replacement)


def _normalize_groups(mapping):
    """Convert ``mapping`` into a list of dict groups."""
    if isinstance(mapping, dict):
        return [mapping]
    if isinstance(mapping, (list, tuple)):
        for group in mapping:
            if not isinstance(group, dict):
                raise TypeError("every mapping group must be a dict")
        return list(mapping)
    raise TypeError("mapping must be a dict or a list of dicts")


def _map_value(value, group):
    if isinstance(value, list):
        return [_map_value(v, group) for v in value]
    if isinstance(value, tuple):
        return tuple(_map_value(v, group) for v in value)
    if isinstance(value, dict):
        return {k: _map_value(v, group) for k, v in value.items()}
    try:
        if value in group:
            return group[value]
    except TypeError:
        # Unhashable scalar-like value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Apply one or more mapping groups to ``data``.

    ``mapping`` is either a single dict (one group) or a list of dicts
    (several groups). Groups are applied in order, so a replacement made by
    one group is visible to the following groups. Each element found as a
    key in a group is replaced by the corresponding value.

    ``data`` may be a list, a tuple, a dict (values are processed) or a
    single value; the same kind of object is returned.

    Raises:
        TypeError: if ``mapping`` is not a dict or a list of dicts.
    """
    groups = _normalize_groups(mapping)
    result = data
    for group in groups:
        result = _map_value(result, group)
    return result
