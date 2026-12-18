"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
Only the Python standard library is used.
"""

import math
import numbers


def _is_real_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _ensure_iterable(data, func_name):
    """Raise TypeError if data is None, a string/bytes, or not iterable."""
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError(f"{func_name} expects a list-like collection, got {type(data).__name__}")
    try:
        iter(data)
    except TypeError as exc:
        raise TypeError(f"{func_name} expects an iterable, got {type(data).__name__}") from exc


def _safe_equal(left, right):
    """Equality check that never propagates exceptions."""
    try:
        return bool(left == right)
    except Exception:  # noqa: BLE001 - equality of arbitrary objects must not crash
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects real numbers (bool is not allowed)")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not a list-like collection.
    """
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    _ensure_iterable(data, "filter_data")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number (bool is rejected).
    """
    if not _is_real_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements in first-occurrence order.

    Hashable and unhashable items are both supported; equality is used for
    unhashable items.

    Raises:
        TypeError: if data is not a list-like collection.
    """
    _ensure_iterable(data, "extract_unique")
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_safe_equal(item, existing) for existing in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every scalar equal to target with replacement.

    - list  -> returns a new list with each element processed
    - tuple -> returns a new tuple with each element processed
    - dict  -> returns a new dict; values are processed, keys are kept as-is
    - other -> returned as replacement if equal to target, otherwise unchanged

    The return value is always the same kind as the input container.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if _safe_equal(data, target):
        return replacement
    return data


def _map_value(value, mapping):
    """Apply mapping to a value, recursing into lists, tuples and dict values."""
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar cannot be a mapping key; leave it unchanged.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once according to a mapping dict {old: new}.

    - list  -> returns a new list with each element mapped
    - tuple -> returns a new tuple with each element mapped
    - dict  -> returns a new dict; values are mapped, keys are kept as-is
    - other -> returns mapping[value] if present, otherwise the value itself

    Mapping is applied in a single pass (no chained replacements).

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects mapping to be a dict")
    return _map_value(data, mapping)
