"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
unique element extraction, recursive replacement, and batch mapping/replacement.
"""

from collections import Counter
from collections.abc import Mapping
from numbers import Real


def _check_real(value, name):
    if not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if value != value:  # NaN check
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Items that satisfy the condition are retained; others are dropped.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument."""
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def _same_element(a, b):
    """Type-aware equality: values of different types are distinct elements."""
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:
        return a is b


def extract_unique(data):
    """Return the elements that occur exactly once in data, preserving original order.

    Elements are compared by type and value, so 1, 1.0 and True are distinct.
    """
    items = list(data)
    try:
        keys = [(type(item), item) for item in items]
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]
    except TypeError:
        # Unhashable elements: fall back to type-aware equality counting.
        return [
            item
            for item in items
            if sum(1 for other in items if _same_element(other, item)) == 1
        ]


def _transform(data, fn):
    """Apply fn to every leaf value of data, recursing into dicts, lists and tuples.

    Dict keys are left untouched; only values are processed. The returned
    structure has the same kind as the input.
    """
    if isinstance(data, dict):
        return {key: _transform(value, fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, fn) for item in data)
    return fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (its values are processed), a tuple, or a single
    value. Nested structures are processed recursively. Returns the same kind
    of structure as the input.
    """

    def replace_leaf(value):
        return replacement if value == target else value

    return _transform(data, replace_leaf)


def _to_mapping(mapping):
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        pairs = list(mapping)
        result = {}
        for pair in pairs:
            old, new = pair
            result[old] = new
        return result
    except (TypeError, ValueError) as exc:
        raise TypeError(
            "mapping must be a dict or an iterable of (old, new) pairs"
        ) from exc


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    mapping may be a dict or an iterable of (old, new) pairs. Each leaf value
    found as a key in mapping is replaced with its mapped value; other values
    are kept. data may be a list, a dict (its values are processed), a tuple,
    or a single value. Returns the same kind of structure as the input.
    """
    lookup = _to_mapping(mapping)

    def map_leaf(value):
        try:
            if value in lookup:
                return lookup[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _transform(data, map_leaf)
