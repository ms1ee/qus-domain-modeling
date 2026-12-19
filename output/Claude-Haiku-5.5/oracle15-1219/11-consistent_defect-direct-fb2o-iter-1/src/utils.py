"""Data processing utilities.

Functions:
    compare_numbers(a, b)                      -> -1 / 0 / 1
    filter_data(data, condition)               -> list
    create_adder(n)                            -> callable(x)
    extract_unique(data)                       -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from decimal import Decimal
from fractions import Fraction

_NUMERIC_TYPES = (int, float, Decimal, Fraction)


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, _NUMERIC_TYPES) and not isinstance(value, bool)


def _is_nan(value):
    """Return True if value is a NaN (works for float and Decimal)."""
    try:
        return value != value
    except Exception:  # pragma: no cover - defensive
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if a == b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Deduplicate data: return the distinct elements in original order.

    The first occurrence of each element is kept; later duplicates are dropped.
    Works for hashable and unhashable elements.
    """
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality-based comparison.
            if any(item == other for other in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _values_equal(a, b):
    """Equality that does not treat booleans and numbers as interchangeable."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - A list is returned as a list, a tuple as a tuple, a dict as a dict
      (keys are kept, values are processed).
    - A single value is returned as replacement if it equals target, else unchanged.
    - Nested structures are searched at any depth.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _lookup(value, mapping):
    """Return mapping[value] if value is a key in mapping, otherwise value."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def _apply_mapping(data, mapping):
    if isinstance(data, dict):
        return {key: _apply_mapping(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_apply_mapping(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_apply_mapping(item, mapping) for item in data)
    return _lookup(data, mapping)


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of {old: new}.

    - A list is returned as a list, a tuple as a tuple, a dict as a dict
      (keys are kept, values are processed).
    - A single value is replaced if it is a key of mapping, otherwise returned unchanged.
    - Replacements are applied in a single pass (no chaining between entries).
    - Nested structures are processed at any depth.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old: new}")
    return _apply_mapping(data, mapping)
