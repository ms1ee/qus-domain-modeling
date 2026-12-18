"""Core data processing functions.

Each function is pure: inputs are never mutated and new objects are returned.
"""

import math
from collections.abc import Callable, Iterable
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(x: Any, y: Any) -> bool:
    """Equality that does not treat booleans as equal to integers (True != 1)."""
    if isinstance(x, bool) != isinstance(y, bool):
        return False
    return x == y


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    for label, value in (("a", a), ("b", b)):
        if not _is_number(value):
            raise TypeError(f"{label} must be an int or float, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError(f"{label} must not be NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of `data` for which `condition(item)` is truthy.

    Raises:
        TypeError: if `condition` is not callable or `data` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable:
    """Create and return a function `add(x)` that returns `x + n`.

    Raises:
        TypeError: if `n` is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError(f"n must be an int or float, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.addend = n
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of `data` in order of first appearance.

    Works for hashable and unhashable elements alike.

    Raises:
        TypeError: if `data` is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    seen_hashable: set = set()
    seen_unhashable: list = []
    result: list = []
    for item in data:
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


def _recursive_replace(data, target, replacement):
    if _values_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: _recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [_recursive_replace(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(_recursive_replace(v, target, replacement) for v in data)
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of `target` with `replacement`.

    - If `data` is a list, a new list is returned with each element processed.
    - If `data` is a tuple, a new tuple is returned with each element processed.
    - If `data` is a dict, a new dict is returned whose values are processed
      (keys are left unchanged).
    - Otherwise `data` itself is compared with `target` and replaced if equal.

    The replacement is not searched further. The return value is the same kind
    as the input.
    """
    return _recursive_replace(data, target, replacement)


def _map_value(value, mapping: dict):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping; keep them unchanged.
        pass
    return value


def batch_map_replace(data, mapping: dict):
    """Replace elements in `data` according to `mapping` in a single pass.

    - list: a new list with each element mapped (single level).
    - tuple: a new tuple with each element mapped (single level).
    - dict: a new dict whose values are mapped (keys are left unchanged).
    - single value: returned mapped if present in `mapping`, else unchanged.

    Mapped values are not re-mapped, so chained replacements do not occur.

    Raises:
        TypeError: if `mapping` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    if isinstance(data, dict):
        return {k: _map_value(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_map_value(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(_map_value(v, mapping) for v in data)
    return _map_value(data, mapping)
