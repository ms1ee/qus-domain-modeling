"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers


def _is_number(value):
    """Return True for real numeric values (booleans are rejected)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric inputs and ValueError for NaN inputs.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not accept NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. Original order is preserved.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each distinct element of
    ``data``, preserving the original order. Unhashable elements are supported
    through equality comparison.

    Raises TypeError if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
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


def _matches(value, target):
    """Safely test whether ``value`` equals ``target``."""
    if value is target:
        return True
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - ``data`` may be a list, tuple, dict (values are processed, keys are kept)
      or a single value.
    - The returned object has the same kind as ``data``.
    - The input is not modified.
    """
    if _matches(data, target):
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


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` (a dict of
    old -> new values) in a single pass, recursing into nested containers.

    - ``data`` may be a list, tuple, dict (values are processed, keys are kept)
      or a single value.
    - The returned object has the same kind as ``data``.
    - Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def _map(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping; recurse instead.
            pass
        if isinstance(value, dict):
            return {key: _map(item) for key, item in value.items()}
        if isinstance(value, list):
            return [_map(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_map(item) for item in value)
        return value

    return _map(data)
