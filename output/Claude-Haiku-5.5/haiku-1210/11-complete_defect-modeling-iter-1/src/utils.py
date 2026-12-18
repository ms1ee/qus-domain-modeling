"""Data processing utilities.

Provides the core functions of the data processing module:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import numbers
from collections.abc import Mapping
from typing import Any, Callable, Dict, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _safe_equal(a: Any, b: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _lookup(value: Any, mapping: Mapping) -> tuple:
    """Return (found, replacement) for a value looked up in mapping.

    Unhashable values are never found in the mapping.
    """
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, None


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of data for which condition(item) is truthy.

    Raises TypeError if condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function that adds n to its argument.

    Raises TypeError if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, preserving order.

    Works with unhashable elements (e.g. lists or dicts) using equality comparison.
    """
    result: List[Any] = []
    seen_set: set = set()
    seen_list: List[Any] = []
    for item in data:
        try:
            if item in seen_set:
                continue
            seen_set.add(item)
        except TypeError:
            if item in seen_list:
                continue
            seen_list.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a new list with elements processed
    - tuple -> returns a new tuple with elements processed
    - dict  -> returns a new dict with values processed (keys are kept)
    - other -> returns replacement if equal to target, otherwise the value itself
    The original data is not modified.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _normalize_mapping(mapping) -> Mapping:
    """Accept a Mapping or an iterable of (old, new) pairs."""
    if isinstance(mapping, Mapping):
        return mapping
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc


def _map_value(value, mapping: Mapping):
    found, replacement = _lookup(value, mapping)
    if found:
        return replacement
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Apply a batch of old->new replacements to data in a single pass.

    - mapping: dict (or iterable of (old, new) pairs) describing replacements.
    - data may be a list, a dict (values are processed), tuple, or a single value.
    - Each element found as a key in mapping is replaced by its mapped value.
    - Replacement values are not re-mapped (no chained replacement).
    Returns the same kind of structure as data.
    """
    normalized = _normalize_mapping(mapping)
    return _map_value(data, normalized)
