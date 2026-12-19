"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving de-duplication, recursive replacement and batch mapping.
"""

import math
import numbers
from collections.abc import Mapping
from typing import Any, Callable, Iterable, List


def _ensure_real(value: Any, name: str) -> None:
    """Raise if *value* is not a usable real number (bool and NaN are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Suitable for sorting keys and threshold judgments.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of *data* for which
    ``condition(item)`` is truthy, preserving original order.

    Raises:
        TypeError: if *condition* is not callable or *data* is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if *n* is not a real number.
        ValueError: if *n* is NaN.
    """
    _ensure_real(n, "n")

    def adder(x):
        _ensure_real(x, "x")
        return x + n

    adder.__name__ = "adder"
    adder.__doc__ = f"Add {n!r} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of *data* in first-occurrence order.

    Hashable items are tracked with a set; unhashable items fall back to
    equality comparison. Uniqueness follows Python equality (so ``1``,
    ``1.0`` and ``True`` are considered the same element).

    Raises:
        TypeError: if *data* is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result: List[Any] = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: compare by equality against kept results.
            if item in result:
                continue
        result.append(item)
    return result


def _map_leaves(data, fn: Callable[[Any], Any]):
    """Apply *fn* to every leaf value of a nested structure.

    Lists, tuples and dict values are traversed recursively and the same
    container kind is returned. Dict keys are left untouched.
    """
    if isinstance(data, list):
        return [_map_leaves(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_leaves(item, fn) for item in data)
    if isinstance(data, dict):
        return {key: _map_leaves(value, fn) for key, value in data.items()}
    return fn(data)


def _equals(value: Any, target: Any) -> bool:
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every leaf equal to *target* with *replacement*.

    Args:
        data: a list, a dict (only its values are processed), or a single value.
        target: the value to search for.
        replacement: the value to substitute.

    Returns:
        A structure of the same kind as *data* with replacements applied.
        Replacement values are not themselves traversed.
    """
    def fn(value):
        return replacement if _equals(value, target) else value

    return _map_leaves(data, fn)


def batch_map_replace(data, mapping):
    """Replace leaves in a single pass using a mapping ``{old: new}``.

    Each leaf found as a key in *mapping* is replaced by its mapped value.
    Replacements are not chained (a mapped value is never mapped again).
    Unhashable leaves are left unchanged.

    Args:
        data: a list, a dict (only its values are processed), or a single value.
        mapping: a dict-like object mapping old values to new values.

    Returns:
        A structure of the same kind as *data* with mappings applied.

    Raises:
        TypeError: if *mapping* is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def fn(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            pass
        return value

    return _map_leaves(data, fn)
