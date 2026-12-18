"""Data processing utilities.

Public API (see the Interface section of the PRD):
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections.abc import Hashable


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(a, b):
    """Strict equality: bool is never treated as equal to a non-bool."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects int or float, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not numeric. The returned function raises
    TypeError if x is not numeric.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder expects int or float, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"adder expects int or float, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data):
    """Return a list of first-occurring unique elements, preserving original order.

    Works for hashable and unhashable elements alike.
    """
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
        if isinstance(item, Hashable):
            if item in seen_hashable:
                continue
            if any(_same(item, prev) for prev in seen_unhashable):
                continue
            seen_hashable.add(item)
        else:
            if any(_same(item, prev) for prev in seen_unhashable):
                continue
            if any(_same(item, prev) for prev in result):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - If data itself equals target, replacement is returned.
    - Lists, tuples and dicts are traversed recursively (dict values only;
      keys are left untouched). The same container kind is returned.
    - Any other value is returned unchanged if it does not match target.
    The input is not modified.
    """
    if _same(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _build_lookup(mapping):
    """Flatten a mapping into a dict of element -> replacement.

    Keys may be single hashable elements or groups given as set/frozenset;
    every member of a group maps to the group's value. Conflicting
    assignments for the same element raise ValueError.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    lookup = {}
    for key, value in mapping.items():
        if isinstance(key, (set, frozenset)):
            members = list(key)
        else:
            members = [key]
        for member in members:
            if member in lookup and not _same(lookup[member], value):
                raise ValueError(f"conflicting mapping for element {member!r}")
            lookup[member] = value
    return lookup


def _map_value(value, lookup):
    """Map a single value using the lookup table, without chained replacement."""
    if isinstance(value, Hashable):
        try:
            if value in lookup:
                return lookup[value]
        except TypeError:
            pass
    return value


def _batch_apply(data, lookup):
    if isinstance(data, Hashable):
        try:
            if data in lookup:
                return lookup[data]
        except TypeError:
            pass
    if isinstance(data, list):
        return [_batch_apply(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_apply(item, lookup) for item in data)
    if isinstance(data, dict):
        return {key: _batch_apply(value, lookup) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Batch-map elements of data according to mapping.

    mapping is a dict whose keys are elements (or frozenset/set groups of
    elements) and whose values are the replacements. Each element is looked
    up once, so replacements are not chained.

    data may be a list, a tuple, a dict (values are processed, keys are kept)
    or a single value. The same kind of container is returned.
    """
    lookup = _build_lookup(mapping)
    return _batch_apply(data, lookup)
