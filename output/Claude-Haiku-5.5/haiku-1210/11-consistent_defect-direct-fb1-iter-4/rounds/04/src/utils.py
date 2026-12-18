"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
unique element extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Callable, Dict


def _check_real(value: Any, name: str) -> None:
    """Accept real numbers, including Decimal, but reject bool and complex."""
    if isinstance(value, bool) or not isinstance(value, numbers.Number):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, complex):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _is_nan(value: Any) -> bool:
    try:
        return value != value
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list with the items for which condition(item) is truthy removed.

    Items that meet the criteria are dropped (for example, to clean data or
    filter out log entries). Items that do not meet the criteria are kept,
    in their original order.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if not condition(item)]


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
    if isinstance(value, (set, frozenset)):
        items = [_replace_recursive(item, target, replacement) for item in value]
        return type(value)(items)
    if isinstance(value, dict):
        return {k: _replace_recursive(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (only values are processed), or a single value.
    The returned object is of the same kind as the input. Tuples, sets and
    frozensets are handled as well and returned as the same type.
    """
    return _replace_recursive(data, target, replacement)


def _build_flat_mapping(mapping: Mapping) -> Dict[Any, Any]:
    """Expand a mapping into a flat element -> replacement lookup.

    Keys may be single elements or element groups (set, frozenset, or tuple).
    A group key maps each of its members to the replacement. Direct single
    element keys take precedence over group members. A tuple key is also kept
    as an exact match.
    """
    flat: Dict[Any, Any] = {}
    # Pass 1: group members (do not override anything already set).
    for key, new_value in mapping.items():
        if isinstance(key, (set, frozenset, tuple)):
            for member in key:
                try:
                    flat.setdefault(member, new_value)
                except TypeError:
                    continue
    # Pass 2: direct keys (including tuple keys as exact matches) always win.
    for key, new_value in mapping.items():
        try:
            flat[key] = new_value
        except TypeError:
            continue
    return flat


def _map_value(value: Any, flat: Dict[Any, Any]) -> Any:
    try:
        if value in flat:
            return flat[value]
    except TypeError:
        pass
    if isinstance(value, list):
        return [_map_value(item, flat) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, flat) for item in value)
    if isinstance(value, dict):
        return {k: _map_value(v, flat) for k, v in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Map elements of data according to mapping in a single pass.

    mapping is a dict. Each key is either a single element or a group of
    elements (set, frozenset, or tuple) that all map to the same replacement.
    Replacements are not chained.

    data may be a list, a dict (only values are processed), or a single value.
    The returned object is of the same kind as the input.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    flat = _build_flat_mapping(mapping)
    return _map_value(data, flat)
