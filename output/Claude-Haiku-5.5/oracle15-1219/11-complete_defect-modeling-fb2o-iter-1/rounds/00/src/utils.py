"""Data Processing Module.

Provides the core data processing utilities of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
from collections.abc import Iterable
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers (int/float), excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_plain_iterable(value: Any) -> bool:
    """Return True for iterables that are not strings or bytes."""
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes, bytearray))


def _same_value(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans as integers (True != 1)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. Original order is preserved.
    """
    if not _is_plain_iterable(data):
        raise TypeError("filter_data expects an iterable (not a string) as data")
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``add(x)`` that returns ``x + n``."""
    if not _is_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, keeping order.

    Hashable items are tracked with a set; unhashable items (e.g. lists or
    dicts) are compared by equality.
    """
    if not _is_plain_iterable(data):
        raise TypeError("extract_unique expects an iterable (not a string) as data")

    result: List[Any] = []
    seen = set()
    unhashable: List[Any] = []
    for item in data:
        try:
            hash(item)
        except TypeError:
            if item in unhashable:
                continue
            unhashable.append(item)
        else:
            if item in seen:
                continue
            seen.add(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every element equal to ``target`` with ``replacement``.

    Nested lists, tuples and dicts are traversed recursively. Dict keys are
    kept unchanged; dict values are processed. The returned object has the
    same container type as the input. A replacement value is inserted as-is
    and is not traversed further.
    """

    def walk(value):
        if _same_value(value, target):
            return replacement
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, tuple):
            return tuple(walk(v) for v in value)
        return value

    return walk(data)


def batch_map_replace(data, mapping):
    """Replace elements in a single pass using ``mapping`` (old -> new).

    ``mapping`` must be a dict. Every element found as a key in the mapping is
    replaced by its mapped value. Replacements are not chained: a mapped value
    is never looked up again. Nested lists, tuples and dicts (values only) are
    traversed. The returned object has the same container type as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects a dict mapping")

    def lookup(value):
        try:
            found = value in mapping
        except TypeError:
            return False, value
        if found:
            return True, mapping[value]
        return False, value

    def walk(value):
        hit, new_value = lookup(value)
        if hit:
            return new_value
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, tuple):
            return tuple(walk(v) for v in value)
        return value

    return walk(data)
