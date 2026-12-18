"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
from typing import Any, Callable, Dict, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not an int or float.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return unique elements of data in order of first occurrence.

    Works with both hashable and unhashable elements.
    """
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
    """Equality check that also requires identical types (avoids 1 == True pitfalls)."""
    return type(value) is type(target) and value == target


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - If data is a list, a new list is returned with each item processed.
    - If data is a dict, a new dict is returned with each value processed (keys unchanged).
    - Otherwise, data is returned as-is unless it matches target, in which case
      replacement is returned.

    A list or dict that equals target (same type and value) is replaced as a whole.
    The input is never mutated.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar-like values cannot be keys in the mapping.
        pass
    return value


def batch_map_replace(data, mapping: Dict[Any, Any]):
    """Replace elements according to mapping (old -> new) in batch.

    - If data is a list, a new list is returned with each item mapped.
    - If data is a dict, a new dict is returned with each value mapped (keys unchanged).
    - Otherwise, a single value is returned mapped if it is a key in mapping.

    Nested lists and dicts are processed recursively. The input is never mutated.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
