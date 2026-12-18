"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from collections.abc import Iterable, Mapping
import numbers


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_plain_iterable(data):
    """Return True for iterables that are not strings or bytes."""
    return isinstance(data, Iterable) and not isinstance(data, (str, bytes))


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items for which condition(item) is truthy.

    Raises TypeError if data is not an iterable (strings excluded) or
    condition is not callable.
    """
    if not _is_plain_iterable(data):
        raise TypeError("filter_data requires an iterable data source")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements in first-occurrence order.

    Handles unhashable elements (e.g. lists, dicts) via equality comparison.
    Raises TypeError if data is not an iterable (strings excluded).
    """
    if not _is_plain_iterable(data):
        raise TypeError("extract_unique requires an iterable data source")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _map_structure(data, func):
    """Apply func to every leaf value inside nested lists, tuples and dicts.

    Dict keys are preserved; dict values are processed recursively.
    Returns the same container kind as the input.
    """
    if isinstance(data, list):
        return [_map_structure(item, func) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_structure(item, func) for item in data)
    if isinstance(data, dict):
        return {key: _map_structure(value, func) for key, value in data.items()}
    return func(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (values are processed), or a single value.
    Nested containers are processed recursively. Returns the same kind of
    object as the input.
    """

    def _replace(value):
        return replacement if value == target else value

    return _map_structure(data, _replace)


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping of old -> new values.

    Each element is replaced in a single pass (no chained replacement).
    data may be a list, a dict (values are processed), or a single value.
    Nested containers are processed recursively. Returns the same kind of
    object as the input.

    Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("batch_map_replace requires a mapping")

    def _map(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable values cannot be keys in the mapping.
            return value
        return value

    return _map_structure(data, _map)
