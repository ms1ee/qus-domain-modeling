"""Data processing utilities.

This module provides the core data processing operations of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from collections.abc import Iterable, Mapping
from numbers import Real


def _is_real_number(value):
    """Return True for int/float-like real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_number(value, name):
    if not _is_real_number(value):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _as_iterable(data, name):
    """Validate that data is a non-string iterable and return an iterator."""
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")
    return iter(data)


def _equals(value, target):
    """Safe equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 1 if a > b, 0 if a == b.

    Raises:
        TypeError: if either argument is not a real number (booleans are rejected).
        ValueError: if either argument is NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a != a or b != b:
        raise ValueError("cannot compare NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable collection of items.
        condition: a callable taking one item and returning a truthy/falsy value.

    Raises:
        TypeError: if condition is not callable or data is not an iterable collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _as_iterable(data, "data")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument.

    Args:
        n: the real number to add.

    Returns:
        A callable adder(x) returning x + n.

    Raises:
        TypeError: if n or the argument passed to the returned function is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving original order.

    Hashable elements are deduplicated with a set; unhashable elements
    (e.g. lists or dicts) are deduplicated with equality comparisons.

    Raises:
        TypeError: if data is not an iterable collection.
    """
    items = _as_iterable(data, "data")
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in items:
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
    """Recursively replace every element equal to target with replacement.

    The function walks through lists, tuples and dicts (dict values are processed,
    keys are kept as they are). The original input is never mutated; a new structure
    of the same kind is returned. Replacement values are inserted as-is and not
    traversed further.

    Args:
        data: a list, a dict or a single value.
        target: the value to be replaced.
        replacement: the value to insert in place of target.

    Returns:
        A structure of the same kind as data with replacements applied,
        or replacement / the original scalar value for single values.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _normalize_mapping(mapping):
    """Convert a mapping or an iterable of (old, new) pairs into a dict."""
    if isinstance(mapping, Mapping):
        return dict(mapping)
    if isinstance(mapping, (str, bytes)) or not isinstance(mapping, Iterable):
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")
    result = {}
    for pair in mapping:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("each mapping pair must be an (old, new) tuple of length 2")
        result[pair[0]] = pair[1]
    return result


def _lookup(value, mapping):
    """Return (True, new_value) if value is a mapping key, otherwise (False, value)."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values can never be mapping keys.
        pass
    return False, value


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of old -> new values.

    Each element is looked up in the mapping in a single pass (no chained
    replacement). Lists, tuples and dicts are traversed recursively; dict keys
    are kept unchanged and only values are processed.

    Args:
        data: a list, a dict or a single value.
        mapping: a dict, or an iterable of (old, new) pairs.

    Returns:
        A structure of the same kind as data with mapped values, or the mapped
        value / original value for single values.

    Raises:
        TypeError: if mapping is of an unsupported type.
        ValueError: if a pair in an iterable mapping is malformed.
    """
    lookup_table = _normalize_mapping(mapping)
    return _batch_map(data, lookup_table)


def _batch_map(data, lookup_table):
    found, new_value = _lookup(data, lookup_table)
    if found:
        return new_value
    if isinstance(data, list):
        return [_batch_map(item, lookup_table) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, lookup_table) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, lookup_table) for key, value in data.items()}
    return data
