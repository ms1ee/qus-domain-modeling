"""Data processing utilities for the localized data processing platform.

Public interface:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_container(value):
    """Return True for container types that are traversed recursively."""
    return isinstance(value, (list, tuple, dict))


def _values_equal(value, target):
    """Safely compare two values for equality, never raising."""
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (int or float).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two int or float values")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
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
        raise TypeError("filter_data expects condition to be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("filter_data expects data to be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not an int or float.
    """
    if not _is_number(n):
        raise TypeError("create_adder expects n to be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Hashable items are de-duplicated with a set; unhashable items (such as
    lists or dicts) are de-duplicated by equality.

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("extract_unique expects an iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(_values_equal(existing, item) for existing in result):
                continue
        result.append(item)
    return result


def _transform(data, leaf_fn):
    """Apply leaf_fn to every value inside data, recursively.

    leaf_fn(value) returns a tuple (matched, new_value). When matched is True
    the value is replaced by new_value and no further recursion happens into it.
    When not matched and the value is a container, recursion continues.

    Containers keep their kind: lists return lists, tuples return tuples,
    and dicts return dicts (only values are processed; keys are kept).
    A scalar input returns the processed scalar.
    """
    if isinstance(data, dict):
        return {key: _transform_item(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform_item(value, leaf_fn) for value in data]
    if isinstance(data, tuple):
        return tuple(_transform_item(value, leaf_fn) for value in data)
    return _transform_item(data, leaf_fn)


def _transform_item(value, leaf_fn):
    """Process a single value using leaf_fn, recursing into containers if needed."""
    matched, new_value = leaf_fn(value)
    if matched:
        return new_value
    if _is_container(value):
        return _transform(value, leaf_fn)
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    Args:
        data: a list, a dict (its values are processed), a tuple, or a single value.
        target: the value to search for.
        replacement: the value to substitute.

    Returns:
        A new object of the same kind as data, with replacements applied.
    """
    def leaf(value):
        if _values_equal(value, target):
            return True, replacement
        return False, None

    return _transform(data, leaf)


def batch_map_replace(data, mapping):
    """Replace elements in data according to a mapping dictionary in a single pass.

    Each element found as a key in mapping is replaced by its mapped value.
    Replacements are not chained: a mapped value is not looked up again.

    Args:
        data: a list, a dict (its values are processed), a tuple, or a single value.
        mapping: a dict of {old_value: new_value}.

    Returns:
        A new object of the same kind as data, with mappings applied.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects mapping to be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable values cannot be mapping keys.
            pass
        return False, None

    return _transform(data, leaf)
