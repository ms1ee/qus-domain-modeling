"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
unique element extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Callable, List


def _check_real(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument."""
    _check_real(n, "n")

    def adder(x):
        return x + n

    return adder


def extract_unique(data) -> list:
    """Return elements occurring exactly once in data, preserving original order."""
    if data is None or isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    items = list(data)
    try:
        counts = Counter(items)
        return [x for x in items if counts[x] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [x for x in items if sum(1 for y in items if y == x) == 1]


def _is_match(value: Any, target: Any) -> bool:
    try:
        return bool(value == target)
    except Exception:
        return False


def _replace_recursive(value: Any, target: Any, replacement: Any) -> Any:
    if _is_match(value, target):
        return replacement
    if isinstance(value, list):
        return [_replace_recursive(item, target, replacement) for item in value]
    if isinstance(value, tuple):
        return tuple(_replace_recursive(item, target, replacement) for item in value)
    if isinstance(value, dict):
        return {k: _replace_recursive(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (only values are processed), or a single value.
    The returned object is of the same kind as the input. Tuples are handled
    as well and returned as tuples.
    """
    return _replace_recursive(data, target, replacement)


def _lookup_hashable(value: Any, mapping: Mapping):
    """Return (found, new_value) for a hashable value present in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _map_value(value: Any, mapping: Mapping) -> Any:
    found, new_value = _lookup_hashable(value, mapping)
    if found:
        return new_value
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {k: _map_value(v, mapping) for k, v in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Map elements of data according to mapping (old -> new) in a single pass.

    data may be a list, a dict (only values are processed), or a single value.
    Replacements are not chained. The returned object is of the same kind as
    the input.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    return _map_value(data, mapping)
