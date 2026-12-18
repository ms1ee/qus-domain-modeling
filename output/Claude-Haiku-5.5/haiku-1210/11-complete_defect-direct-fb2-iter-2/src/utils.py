"""Data processing utilities.

This module provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""

import numbers
from typing import Any, Callable, Dict, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True if value is a real number (booleans are excluded)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_match(value: Any, target: Any) -> bool:
    """Return True if value matches target.

    Matching requires the same type and equal values, so that, for example,
    ``True`` does not accidentally match ``1``.
    """
    if value is target:
        return True
    return type(value) is type(target) and value == target


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of data for which condition(item) is truthy.

    The original data is not modified.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        """Return x plus the configured offset n."""
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of data in order of first occurrence.

    Works with hashable and unhashable elements alike.

    Raises:
        TypeError: if data is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list, tuple: returns the same kind of container with items processed.
    - dict: returns a new dict with values processed (keys are not changed).
    - any other value: returned as replacement when it matches target,
      otherwise returned unchanged.

    Matching requires the same type and equal value. The input is not modified.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _is_match(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements of data according to a mapping of old value -> new value.

    - list, tuple: returns the same kind of container with items processed.
    - dict: returns a new dict with values processed (keys are not changed).
    - any other value: replaced by mapping[value] if present, else unchanged.

    Nested containers are processed recursively. Matching requires the same
    type and equal value.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of old -> new values")
    return _batch_map(data, mapping)


def _batch_map(data, mapping: Dict[Any, Any]):
    """Internal recursive worker for batch_map_replace."""
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}

    try:
        for old, new in mapping.items():
            if _is_match(data, old):
                return new
    except TypeError:
        pass
    return data
