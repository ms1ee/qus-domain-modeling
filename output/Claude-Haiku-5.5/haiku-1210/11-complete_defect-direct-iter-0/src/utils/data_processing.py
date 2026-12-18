"""Data processing functions: comparison, filtering, adders, deduplication,
recursive replacement and batch mapping."""

import math
from collections.abc import Callable, Iterable
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_number(value: Any, name: str) -> None:
    if not _is_number(value):
        raise TypeError(f"{name} must be an int or float, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing items for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable
    (strings, bytes and dicts are rejected as data containers).
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes, dict)):
        raise TypeError(f"data must be a list-like iterable, got {type(data).__name__}")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError(f"data must be iterable, got {type(data).__name__}") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function adder(x) that returns x + n.

    Raises TypeError if n or x is non-numeric, ValueError if n is NaN.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    return adder


def extract_unique(data) -> list:
    """Return the unique elements of data, keeping first-occurrence order.

    Works for hashable and unhashable elements alike.
    """
    if isinstance(data, (str, bytes, dict)):
        raise TypeError(f"data must be a list-like iterable, got {type(data).__name__}")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError(f"data must be iterable, got {type(data).__name__}") from exc

    result: list = []
    seen: set = set()
    unhashable: list = []
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == known for known in unhashable):
                continue
            unhashable.append(item)
        result.append(item)
    return result


def _matches(value: Any, target: Any) -> bool:
    """Strict match: same type and equal value (avoids 1 == True pitfalls)."""
    try:
        return type(value) is type(target) and bool(value == target)
    except Exception:
        return False


def _replace(value: Any, target: Any, replacement: Any) -> Any:
    if _matches(value, target):
        return replacement
    if isinstance(value, dict):
        return {k: _replace(v, target, replacement) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace(v, target, replacement) for v in value)
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (only values are processed), a tuple, or a
    single value. A new structure of the same kind is returned; the input
    is not modified.
    """
    return _replace(data, target, replacement)


def _lookup(value: Any, table: dict) -> tuple[bool, Any]:
    try:
        key = (type(value), value)
        if key in table:
            return True, table[key]
    except TypeError:
        pass
    return False, value


def _map(value: Any, table: dict) -> Any:
    found, new_value = _lookup(value, table)
    if found:
        return new_value
    if isinstance(value, dict):
        return {k: _map(v, table) for k, v in value.items()}
    if isinstance(value, list):
        return [_map(v, table) for v in value]
    if isinstance(value, tuple):
        return tuple(_map(v, table) for v in value)
    return value


def batch_map_replace(data, mapping: dict):
    """Apply a batch mapping {old: new} to data.

    Every element (at any nesting depth) that matches a key of mapping, with
    the same type, is replaced by the corresponding value. data may be a list,
    a dict (only values are processed), a tuple, or a single value; the same
    kind is returned. Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    table = {(type(k), k): v for k, v in mapping.items()}
    return _map(data, table)
