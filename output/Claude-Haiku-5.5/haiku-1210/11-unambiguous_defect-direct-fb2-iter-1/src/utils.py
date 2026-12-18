"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

import numbers


def _check_real(value, name):
    """Ensure ``value`` is a real, non-boolean, non-NaN number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if value != value:  # NaN check (works for float and Decimal)
        raise ValueError(f"{name} must not be NaN")


def _equals(a, b):
    """Safe equality check that never propagates comparison errors."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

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
    """Return a new list containing only the items for which ``condition(item)`` is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be an iterable")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``."""
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` preserving first-occurrence order.

    Works for hashable and unhashable elements alike.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be an iterable")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(_equals(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - ``data`` may be a list, tuple, dict (only values are processed, keys are kept)
      or a single value.
    - The return value has the same container kind as the input.
    - A replaced element is inserted as-is and is not descended into.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _map_scalar(value, mapping):
    """Map a single value via ``mapping``; return it unchanged when not mapped."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        for key, new_value in mapping.items():
            if _equals(value, key):
                return new_value
    return value


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` (a dict of old -> new).

    - ``data`` may be a list, tuple, dict (only values are processed, keys are kept)
      or a single value.
    - Mapping is applied in a single pass; replaced values are not mapped again.
    - The return value has the same container kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    return _map_scalar(data, mapping)
