"""Core data processing utilities.

Public functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _matches(value: Any, target: Any) -> bool:
    """Type-strict equality check (so that 1 does not match True, etc.)."""
    return type(value) is type(target) and bool(value == target)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects numeric arguments, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Any, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing the items of `data` for which `condition` is truthy.

    Raises:
        TypeError: if `data` is not a list or tuple, or `condition` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data expects data to be a list or tuple")
    if not callable(condition):
        raise TypeError("filter_data expects condition to be callable")
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create and return a function that adds `n` to its argument.

    Raises:
        TypeError: if `n` is not a real number, or if the returned function is
            called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("create_adder expects a numeric argument")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("adder expects a numeric argument")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data: Any) -> list:
    """Return the unique elements of `data`, preserving first-occurrence order.

    Works for hashable and unhashable elements alike.

    Raises:
        TypeError: if `data` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique expects data to be a list or tuple")

    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            hash(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if not any(item == existing for existing in result):
                result.append(item)
            continue
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of `target` in `data`.

    - A list, tuple or dict is traversed recursively; the same kind is returned.
    - For dicts, keys are kept unchanged and values are processed.
    - Any other value equal (and of the same type) to `target` is replaced by
      `replacement`.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _lookup(value: Any, mapping: Dict[Any, Any]):
    """Return (True, new_value) if `value` matches a mapping key, else (False, None)."""
    for key, new_value in mapping.items():
        if _matches(value, key):
            return True, new_value
    return False, None


def _map_value(data: Any, mapping: Dict[Any, Any]) -> Any:
    found, new_value = _lookup(data, mapping)
    if found:
        return new_value
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    return data


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace many elements at once using `mapping` (old value -> new value).

    All mappings are applied in a single pass, so replacement values are never
    re-mapped. Lists, tuples and dict values are processed recursively, and the
    same kind of structure is returned. Dict keys are left unchanged.

    Raises:
        TypeError: if `mapping` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects mapping to be a dict")
    return _map_value(data, mapping)
