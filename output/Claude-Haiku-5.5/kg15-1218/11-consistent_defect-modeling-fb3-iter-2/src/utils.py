"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

import math
import numbers


def _is_number(value):
    """Return True for real numeric values (bool is excluded)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_sequence(value):
    return isinstance(value, (list, tuple))


def _safe_equal(a, b):
    """Equality check that never raises and keeps bool/int values distinct."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _strict_equal(a, b):
    """Equality that also requires the same type (1, 1.0 and True are distinct)."""
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _freeze(value):
    """Convert a value into a hashable key that keeps type information.

    Raises:
        TypeError: if the value cannot be converted.
    """
    if isinstance(value, (list, tuple)):
        return ("seq", type(value), tuple(_freeze(item) for item in value))
    if isinstance(value, dict):
        return ("dict", type(value), frozenset((_freeze(k), _freeze(v)) for k, v in value.items()))
    if isinstance(value, (set, frozenset)):
        return ("set", type(value), frozenset(_freeze(item) for item in value))
    hash(value)  # raises TypeError for unhashable objects
    return ("leaf", type(value), value)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects real numbers, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which condition(item) is truthy.

    Raises:
        TypeError: if data is not a list/tuple or condition is not callable.
    """
    if not _is_sequence(data):
        raise TypeError("filter_data expects a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number, or if the returned function
            receives a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a real number")
        return x + n

    return adder


def extract_unique(data):
    """Return the unique elements of data in original order (deduplication).

    Each distinct element is kept once, at the position of its first occurrence.
    Elements are compared by type and value, so 1, 1.0 and True are distinct.
    Accepts any iterable (list, tuple, set, generator, range, ...).

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("extract_unique expects an iterable") from None

    seen_keys = set()
    seen_list = []
    result = []
    for item in items:
        try:
            key = _freeze(item)
            if key in seen_keys:
                continue
            seen_keys.add(key)
        except TypeError:
            # Element cannot be frozen into a key: use pairwise strict equality.
            if any(_strict_equal(item, prior) for prior in seen_list):
                continue
            seen_list.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    Nested lists, tuples and dicts are traversed; for dicts only the values are
    processed. The returned object has the same kind as the input. A matching
    element is replaced as a whole and is not traversed further.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace each element found as a key in mapping with its mapped value.

    data may be a list, a dict (only values are processed) or a single value.
    Nested lists, tuples and dicts are traversed. The returned object has the
    same kind as the input.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects a dict as mapping")

    def _map(value):
        if isinstance(value, list):
            return [_map(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_map(item) for item in value)
        if isinstance(value, dict):
            return {key: _map(item) for key, item in value.items()}
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _map(data)
