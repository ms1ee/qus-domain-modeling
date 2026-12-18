"""Data processing module.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping
and replacement utilities.
"""

from __future__ import annotations

import math
import numbers
from typing import Any, Callable, Iterable, List, Mapping


def _validate_number(value: Any, name: str) -> None:
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _validate_number(a, "a")
    _validate_number(b, "b")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("NaN cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> list:
    """Return a new list containing the items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create and return a function add(x) that returns x + n."""
    _validate_number(n, "n")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return the first occurrence of each unique element, preserving original order.

    Hashable items are tracked with a set; unhashable items fall back to
    equality comparison against already-seen items.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    result: List[Any] = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _is_target(value: Any, target: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a new list with processed items
    - tuple -> returns a new tuple with processed items
    - dict  -> returns a new dict; keys are kept, values are processed
    - other -> returns replacement if equal to target, otherwise the value itself
    """
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _is_target(data, target):
        return replacement
    return data


def _lookup(value: Any, mapping: Mapping) -> tuple:
    """Return (found, mapped_value) for a value; unhashable values are never found."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def batch_map_replace(data: Any, mapping: Mapping) -> Any:
    """Replace elements according to a mapping {old_value: new_value} in a batch.

    Works recursively with the same container semantics as recursive_replace:
    lists and tuples have their items mapped, dicts have their values mapped
    (keys are kept), and single values are replaced if present in mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a mapping (dict-like)")
    if isinstance(data, dict):
        return {k: batch_map_replace(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [batch_map_replace(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(batch_map_replace(item, mapping) for item in data)
    found, mapped = _lookup(data, mapping)
    return mapped if found else data


__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
