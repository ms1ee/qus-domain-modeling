"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

import math
from collections.abc import Callable, Iterable, Mapping
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _equals(a: Any, b: Any) -> bool:
    """Safe equality check that does not treat bool and int as equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects int or float, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing items for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if data is not an iterable (str/bytes excluded) or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable:
    """Create a function ``f(x)`` that returns ``x + n``.

    Raises:
        TypeError: if n is not a real number, or if the generated function
            receives a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder expects int or float, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"adder expects int or float, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return unique elements of ``data`` preserving first-occurrence order.

    Items of different types are considered distinct (e.g. 1 and True, 1 and 1.0).
    Unhashable items are supported and deduplicated by equality.

    Raises:
        TypeError: if data is not iterable (str/bytes excluded).
    """
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    result: list = []
    seen_keys: set = set()
    unhashable_seen: list = []
    for item in data:
        try:
            key = (type(item), item)
            if key in seen_keys:
                continue
            seen_keys.add(key)
        except TypeError:
            if any(_equals(item, existing) and type(item) is type(existing) for existing in unhashable_seen):
                continue
            unhashable_seen.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list  -> returns a new list with processed elements
    - tuple -> returns a new tuple with processed elements
    - dict  -> returns a new dict whose values are processed (keys unchanged)
    - other -> returned as the replacement if equal to target, else unchanged

    The original data is not modified.
    """

    def _process(value):
        if _equals(value, target):
            return replacement
        if isinstance(value, list):
            return [_process(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_process(item) for item in value)
        if isinstance(value, dict):
            return {key: _process(item) for key, item in value.items()}
        return value

    return _process(data)


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` (a dict of old -> new).

    Each element is replaced at most once (no chained replacement).
    - list  -> returns a new list with processed elements
    - tuple -> returns a new tuple with processed elements
    - dict  -> returns a new dict whose values are processed (keys unchanged)
    - other -> returns the mapped value, or the value itself if not mapped

    Raises:
        TypeError: if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def _process(value):
        for old, new in mapping.items():
            if _equals(value, old):
                return new
        if isinstance(value, list):
            return [_process(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_process(item) for item in value)
        if isinstance(value, dict):
            return {key: _process(item) for key, item in value.items()}
        return value

    return _process(data)
