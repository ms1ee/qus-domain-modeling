"""Data processing utilities.

Provides the Data Processing Module functions:
  - compare_numbers: universal numeric comparison returning -1/0/1
  - filter_data: keep items that satisfy a condition function
  - create_adder: build an addition function from a fixed operand
  - extract_unique: keep elements occurring exactly once, in original order
  - recursive_replace: replace a target value inside nested structures
  - batch_map_replace: replace many values at once using a mapping
"""

from collections import Counter
from numbers import Real


def _is_number(value):
    """Return True for real numeric values (booleans are excluded)."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable of data items.
        condition: a callable taking one item and returning a boolean-like value.

    Raises:
        TypeError: if condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("adder operand must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once, preserving original order.

    Elements that appear more than once are removed entirely.
    Unhashable elements are supported through a slower fallback.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        return [item for item in items if items.count(item) == 1]


def _replace_leaf(value, target, replacement):
    """Replace value with replacement if it equals target."""
    try:
        if value == target:
            return replacement
    except Exception:
        return value
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    Nested lists, tuples and dictionaries are traversed. For dictionaries only
    the values are processed; keys are kept unchanged. The returned object has
    the same kind as the input. A single value is returned replaced if it
    equals target, otherwise unchanged.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return _replace_leaf(data, target, replacement)


def _map_scalar(value, mapping):
    """Return mapping[value] if value is a key of mapping, otherwise value."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: fall back to equality comparison.
        for old, new in mapping.items():
            try:
                if old == value:
                    return new
            except Exception:
                continue
    return value


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    return _map_scalar(data, mapping)


def batch_map_replace(data, mapping):
    """Replace many values in one pass using mapping (old value -> new value).

    Each element is looked up once, so replacements are not chained.
    Lists, tuples and dictionary values are processed recursively; dictionary
    keys are unchanged. The returned object has the same kind as the input.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)
