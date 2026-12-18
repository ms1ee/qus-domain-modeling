"""Data processing utilities for the localized data processing platform.

Public API (see Interface section of the PRD):
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections.abc import Callable, Iterable
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(a: Any, b: Any) -> bool:
    """Equality that does not treat bool and int/float as interchangeable."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric arguments and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], bool]) -> list:
    """Return a new list keeping only the items for which condition(item) is truthy.

    The original data is not modified.
    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function add(x) that returns x + n.

    Raises TypeError if n or the argument passed to the returned function
    is not an int or float.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be an int or float")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data: Iterable) -> list:
    """Return the elements that occur exactly once in data, keeping original order.

    Hashable elements are counted with a dictionary; unhashable elements are
    counted by equality comparison.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counts: dict = {}
        for item in items:
            counts[item] = counts.get(item, 0) + 1
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements present: fall back to equality-based counting.
        result = []
        for i, item in enumerate(items):
            occurrences = sum(1 for other in items if _same(other, item))
            if occurrences == 1:
                result.append(item)
        return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target with replacement.

    - A list is returned as a new list with its elements processed.
    - A tuple is returned as a new tuple with its elements processed.
    - A dict is returned as a new dict whose values are processed (keys kept).
    - A single value is returned as replacement if it equals target,
      otherwise it is returned unchanged.

    The input structure is never mutated.
    """
    if _same(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Replace many elements at once using a mapping of {old_value: new_value}.

    - A list is returned as a new list with each element mapped.
    - A tuple is returned as a new tuple with each element mapped.
    - A dict is returned as a new dict whose values are mapped (keys kept).
    - A single value is returned as mapping[value] if present, else unchanged.

    Nested containers are processed recursively. Each element is mapped at most
    once (no chained replacement). The input structure is never mutated.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old_value: new_value}")

    def _map(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: _map(item) for key, item in value.items()}
        if isinstance(value, list):
            return [_map(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_map(item) for item in value)
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _map(data)
