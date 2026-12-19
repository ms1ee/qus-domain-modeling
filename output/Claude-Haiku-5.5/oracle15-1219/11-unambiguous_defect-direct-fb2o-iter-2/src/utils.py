"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
Only the Python standard library is used.
"""

import math
import numbers
from collections.abc import Iterable


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value):
    try:
        return math.isnan(value)
    except (TypeError, ValueError):
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN, since NaN is unordered.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number. The returned function raises
            TypeError if its argument is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_real_number(x):
            raise TypeError("x must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, preserving first-occurrence order.

    Hashable items are tracked with a set; unhashable items (e.g. lists, dicts)
    are compared by equality.

    Raises:
        TypeError: if data is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")

    result = []
    seen = set()
    unhashable = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if item in unhashable:
                continue
            unhashable.append(item)
        result.append(item)
    return result


def _transform_leaves(data, leaf_fn):
    """Recursively apply leaf_fn to every non-container value in data.

    Lists, tuples and dict values are traversed; the container kind is preserved.
    Dict keys are left untouched. Replacement values returned by leaf_fn are
    not traversed again, so each element is processed exactly once.
    """
    if isinstance(data, dict):
        return {key: _transform_leaves(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform_leaves(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform_leaves(item, leaf_fn) for item in data)
    return leaf_fn(data)


def _safe_equals(left, right):
    try:
        return bool(left == right)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every value equal to target with replacement.

    data may be a list, a dict (only its values are processed), or a single value.
    The same kind of structure is returned; the input is not modified.
    """
    def leaf_fn(leaf):
        return replacement if _safe_equals(leaf, target) else leaf

    return _transform_leaves(data, leaf_fn)


def batch_map_replace(data, mapping):
    """Replace every value found as a key in mapping with its mapped value.

    Replacement is performed in a single pass, so mapped values are not
    mapped again. data may be a list, a dict (only its values are processed),
    or a single value. The same kind of structure is returned.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf_fn(leaf):
        try:
            if leaf in mapping:
                return mapping[leaf]
        except TypeError:
            # Unhashable leaves cannot be mapping keys.
            pass
        return leaf

    return _transform_leaves(data, leaf_fn)
