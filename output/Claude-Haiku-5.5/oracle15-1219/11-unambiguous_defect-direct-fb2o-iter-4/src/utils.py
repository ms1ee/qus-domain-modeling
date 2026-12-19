"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""

import math
import numbers
from collections.abc import Mapping


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _check_number(value, name):
    if not _is_number(value):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a list of the items in data for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be iterable") from None
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number (booleans are rejected).
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return the unique elements of data, keeping first-occurrence order.

    Hashable items are deduplicated with a set; unhashable items (such as
    lists or dicts) are deduplicated by equality comparison.
    """
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be iterable") from None

    result = []
    seen = set()
    for item in iterator:
        try:
            hash(item)
        except TypeError:
            if any(item == existing for existing in result):
                continue
        else:
            if item in seen:
                continue
            seen.add(item)
        result.append(item)
    return result


def _walk(data, visit):
    """Generic structural walker.

    visit(value) returns (matched, new_value). If a value matches, its
    replacement is returned without descending further. Otherwise lists,
    tuples and dict values are processed recursively, preserving container
    type. Dict keys are never modified.
    """
    matched, new_value = visit(data)
    if matched:
        return new_value
    if isinstance(data, list):
        return [_walk(item, visit) for item in data]
    if isinstance(data, tuple):
        return tuple(_walk(item, visit) for item in data)
    if isinstance(data, dict):
        return {key: _walk(value, visit) for key, value in data.items()}
    return data


def _same(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (only its values are processed), or a single
    value. The result has the same kind as the input. Containers that are
    equal to target are replaced as a whole.
    """

    def visit(value):
        if _same(value, target):
            return True, replacement
        return False, None

    return _walk(data, visit)


def batch_map_replace(data, mapping):
    """Replace elements according to mapping (a dict of old -> new).

    data may be a list, a dict (only its values are processed), or a single
    value. Nested lists, tuples and dicts are processed recursively. Each
    element is replaced at most once (single-pass, no chaining). The result
    has the same kind as the input.

    Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def visit(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping.
            pass
        return False, None

    return _walk(data, visit)
