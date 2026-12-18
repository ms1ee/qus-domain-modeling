"""Data processing utilities.

Provides the core operations of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import numbers
from typing import Any, Callable, Dict, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_hashable(value: Any) -> bool:
    """Return True if the value can be hashed."""
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _ensure_iterable_list(data: Any, name: str) -> List[Any]:
    """Convert an iterable input into a list, rejecting strings and non-iterables."""
    if isinstance(data, (str, bytes)):
        raise TypeError(f"{name} must be a list-like iterable, not a string")
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable, got {type(data).__name__}")
    return list(data)


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input (bool is rejected) and
    ValueError for NaN values.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects real numbers (bool is not allowed)")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Order of the original data is preserved.
    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _ensure_iterable_list(data, "data")
    return [item for item in items if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number (bool is rejected).
    """
    if not _is_real_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of ``data`` in order of first occurrence.

    Hashable elements are tracked with a set for speed; unhashable elements
    (such as lists or dicts) are compared by equality.
    """
    items = _ensure_iterable_list(data, "data")
    result: List[Any] = []
    seen_hashable = set()
    for item in items:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        else:
            if item in result:
                continue
            result.append(item)
    return result


def _values_equal(value: Any, target: Any) -> bool:
    """Equality check that avoids treating booleans as equal to integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - If ``data`` itself equals ``target``, ``replacement`` is returned.
    - A list or tuple is processed element by element and returned as the same kind.
    - A dict has its values processed (keys are left unchanged) and is returned as a dict.
    - Any other single value is returned unchanged unless it equals ``target``.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
    """Map a single value (recursing into containers) using ``mapping``."""
    if _is_hashable(value) and value in mapping:
        return mapping[value]
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(val, mapping) for key, val in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to the ``mapping`` dictionary.

    - A list or tuple has each element mapped (nested containers are processed too).
    - A dict has its values mapped (keys are left unchanged).
    - A single value is replaced by ``mapping[value]`` if present, otherwise returned as is.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
