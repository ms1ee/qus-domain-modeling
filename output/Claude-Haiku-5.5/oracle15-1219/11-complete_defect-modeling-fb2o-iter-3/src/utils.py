"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from typing import Any, Callable, Dict, Iterable, List


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects numbers, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list with only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError(f"create_adder expects a number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return unique elements in order of first occurrence.

    Works for unhashable elements as well (falls back to equality checks).
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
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


def _matches(value: Any, target: Any) -> bool:
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - A list, tuple or dict is processed recursively and the same kind is returned.
      For dicts, only the values are processed; keys are left unchanged.
    - Any other value is returned as replacement if it equals target, else unchanged.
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


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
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
        # Unhashable scalar-like value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of old -> new values.

    - A list, tuple or dict is processed recursively and the same kind is returned.
      For dicts, only the values are processed; keys are left unchanged.
    - Any other value is replaced by mapping[value] if present, else returned unchanged.
    Replacement is applied in a single pass, so mapped results are not mapped again.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
