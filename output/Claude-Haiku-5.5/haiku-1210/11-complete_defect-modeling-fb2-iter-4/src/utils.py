"""Core data processing utilities.

Provides the six data processing functions defined in the PRD:
compare_numbers, filter_data, create_adder, extract_unique,
recursive_replace and batch_map_replace.
"""

from collections.abc import Iterable, Mapping


def _is_real_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _ensure_iterable_data(data, func_name):
    """Validate that data is a non-string iterable."""
    if data is None or isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError(f"{func_name} requires an iterable data input (not str/bytes/None)")


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two real numbers (int or float)")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not a valid iterable.
    """
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    _ensure_iterable_data(data, "filter_data")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a real number (int or float)")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works with both hashable and unhashable elements.

    Raises:
        TypeError: if data is not a valid iterable.
    """
    _ensure_iterable_data(data, "extract_unique")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality-based check.
            if item in result:
                continue
        result.append(item)
    return result


def _transform_leaves(data, fn):
    """Recursively apply fn to every leaf value, preserving container types.

    Lists, tuples and dicts (values only) are traversed; any other value is a leaf.
    """
    if isinstance(data, list):
        return [_transform_leaves(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform_leaves(item, fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform_leaves(value, fn) for key, value in data.items()}
    return fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every leaf equal to target with replacement.

    Args:
        data: a list, a dict (its values are processed) or a single value.
        target: the value to be replaced.
        replacement: the value to substitute.

    Returns:
        The same kind of structure as data, with replacements applied.
    """

    def replace_leaf(value):
        return replacement if value == target else value

    return _transform_leaves(data, replace_leaf)


def _lookup(value, mapping):
    """Return mapping[value] if value is a key in mapping, otherwise value itself."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many values at once using a mapping of old -> new values.

    The replacement is performed in a single pass, so replaced values are
    never replaced again.

    Args:
        data: a list, a dict (its values are processed) or a single value.
        mapping: a dict-like object mapping old values to new values.

    Returns:
        The same kind of structure as data, with mappings applied.

    Raises:
        TypeError: if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("batch_map_replace requires a mapping (e.g. dict)")

    def map_leaf(value):
        return _lookup(value, mapping)

    return _transform_leaves(data, map_leaf)
