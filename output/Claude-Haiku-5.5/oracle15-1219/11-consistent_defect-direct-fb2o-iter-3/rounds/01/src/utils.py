"""Core data processing utilities.

Public API (see the project Interface section):
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    drop_data(data, condition) -> list          (complement of filter_data)
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from collections.abc import Callable, Mapping
from numbers import Real


def _check_number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _is_equal(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if condition(item)]


def drop_data(data, condition):
    """Return a new list with the items for which condition(item) is truthy removed.

    This is the complement of filter_data and is useful for data cleaning
    and log filtering where matching records should be discarded.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if not condition(item)]


def create_adder(n) -> Callable:
    """Create and return a function that adds n to its single argument."""
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the distinct elements of data, keeping the first occurrence of each
    and preserving the original order (deduplication).

    Works for hashable and unhashable elements alike.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_is_equal(item, s) for s in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _transform(data, leaf_fn: Callable):
    """Apply leaf_fn to every leaf value inside nested lists, tuples and dicts.

    Dict keys are left untouched; only dict values are processed.
    The returned object has the same container kind as the input.
    """
    if isinstance(data, dict):
        return {k: _transform(v, leaf_fn) for k, v in data.items()}
    if isinstance(data, list):
        return [_transform(v, leaf_fn) for v in data]
    if isinstance(data, tuple):
        return tuple(_transform(v, leaf_fn) for v in data)
    return leaf_fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every leaf equal to target with replacement.

    data may be a list, a dict (only values are processed), or a single value.
    Returns the same kind of structure as the input.
    """
    def leaf(value):
        return replacement if _is_equal(value, target) else value

    return _transform(data, leaf)


def batch_map_replace(data, mapping):
    """Replace leaf values according to mapping (old -> new), in batch.

    data may be a list, a dict (only values are processed), or a single value.
    Leaves not present in mapping are returned unchanged.
    Returns the same kind of structure as the input.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a Mapping (dict-like)")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable values cannot be keys in the mapping.
            pass
        return value

    return _transform(data, leaf)
