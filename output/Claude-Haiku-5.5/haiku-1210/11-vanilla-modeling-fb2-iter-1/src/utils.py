"""Data processing utilities.

Provides the Data Processing Module operations:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections.abc import Iterable


def _ensure_real(value, label):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{label} must be a real number, got {type(value).__name__}"
        )


def _ensure_iterable(data, label):
    """Raise TypeError if data is not iterable."""
    if not isinstance(data, Iterable):
        raise TypeError(f"{label} must be iterable, got {type(data).__name__}")


def _safe_equals(a, b):
    """Equality check that never raises (e.g. for array-like objects)."""
    try:
        return bool(a == b)
    except (TypeError, ValueError):
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a != a or b != b:  # NaN check without float conversion
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    _ensure_iterable(data, "data")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument."""
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works with both hashable and unhashable elements.
    """
    _ensure_iterable(data, "data")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to linear membership check.
            if item in result:
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a new list with processed elements
    - tuple -> returns a new tuple with processed elements
    - dict  -> returns a new dict whose values are processed (keys unchanged)
    - other -> returns replacement if equal to target, otherwise the value itself
    """
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _safe_equals(data, target):
        return replacement
    return data


def _map_value(value, mapping):
    """Apply mapping to a value in a single pass (no chained replacement)."""
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (dict of old -> new).

    - list  -> returns a new list with mapped elements
    - tuple -> returns a new tuple with mapped elements
    - dict  -> returns a new dict whose values are mapped (keys unchanged)
    - other -> returns mapping[value] if present, otherwise the value itself
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _map_value(data, mapping)
