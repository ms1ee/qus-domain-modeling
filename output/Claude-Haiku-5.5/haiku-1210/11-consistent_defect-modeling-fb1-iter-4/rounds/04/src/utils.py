"""Core data processing utilities.

This module implements the Data Processing Module described in the PRD:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

from decimal import Decimal
from numbers import Real
from typing import Any, Callable, Iterable


def _is_number(value: Any) -> bool:
    """Return True for real numeric values.

    Accepts the numbers.Real hierarchy (int, float, Fraction, bool) and
    decimal.Decimal, which is not registered as Real but is a valid number.
    """
    return isinstance(value, (Real, Decimal))


def _is_nan(value: Any) -> bool:
    """Return True if value is NaN (works for float and Decimal)."""
    try:
        return value != value
    except Exception:
        return False


def _equals(a: Any, b: Any) -> bool:
    """Equality check that never raises and keeps booleans distinct from non-booleans.

    Python considers True == 1 and False == 0; for replacement and lookup we
    treat a boolean and a non-boolean as different values.
    """
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _to_list(data: Any, name: str = "data") -> list:
    """Convert an iterable input into a list, rejecting non-iterables and strings."""
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable collection, got {type(data).__name__}")
    return list(data)


def compare_numbers(a: Real, b: Real) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (int, float,
            Fraction, Decimal, ...).
        ValueError: if either argument is NaN (no ordering is defined).
    """
    if not _is_number(a):
        raise TypeError(f"a must be a real number, got {type(a).__name__}")
    if not _is_number(b):
        raise TypeError(f"b must be a real number, got {type(b).__name__}")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    Items for which ``condition`` returns a falsy value are dropped.
    The original input is not modified.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _to_list(data)
    return [item for item in items if condition(item)]


def create_adder(n: Real) -> Callable[[Real], Real]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    addend = n

    def adder(x: Real) -> Real:
        if not _is_number(x):
            raise TypeError(f"x must be a real number, got {type(x).__name__}")
        return x + addend

    adder.__name__ = f"add_{addend}"
    adder.__qualname__ = adder.__name__
    adder.addend = addend  # type: ignore[attr-defined]
    return adder


def extract_unique(data: Iterable) -> list:
    """Return the elements that occur exactly once, preserving original order.

    Works for hashable and unhashable elements alike. Booleans and
    non-booleans with equal numeric value (e.g. True and 1) are distinct.
    """
    items = _to_list(data)
    try:
        counts: dict = {}
        for item in items:
            key = (isinstance(item, bool), item)
            counts[key] = counts.get(key, 0) + 1
        return [item for item in items if counts[(isinstance(item, bool), item)] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        result = []
        for item in items:
            occurrences = sum(1 for other in items if _equals(other, item))
            if occurrences == 1:
                result.append(item)
        return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - If ``data`` equals ``target`` it is replaced by ``replacement``.
    - Lists and tuples are processed element by element and returned as the same kind.
    - Dicts have their values processed (keys are left unchanged) and are returned as dicts.
    - Any other value is returned unchanged unless it equals ``target``.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _map_value(value: Any, mapping: dict) -> Any:
    """Map a single value through ``mapping``; unmapped values are returned unchanged."""
    for key, mapped in mapping.items():
        if _equals(value, key):
            return mapped
    return value


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Replace many elements at once according to ``mapping`` (old value -> new value).

    - list / tuple: each element is mapped; the same kind is returned.
    - dict: values are mapped; keys are left unchanged.
    - single value: returned mapped if present in ``mapping``, otherwise unchanged.

    Mapping is applied in a single pass, so replaced values are never mapped again.
    Booleans and non-booleans with equal numeric value (e.g. True and 1) are distinct.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    return _map_value(data, mapping)
