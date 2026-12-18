"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List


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

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition: Callable[[Any], bool]) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    The original input is not modified.
    Raises TypeError if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not numeric, and TypeError from the
    returned function if ``x`` is not numeric.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in order of first occurrence.

    Works with hashable and unhashable elements alike.
    Raises TypeError if ``data`` is not a list/tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list, got {type(data).__name__}")

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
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


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - If ``data`` equals ``target`` it is replaced by ``replacement``.
    - Lists and tuples are processed element by element and returned as the same kind.
    - Dict values are processed recursively; keys are left unchanged.
    - Any other value is returned unchanged.

    The original input is not modified.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def _safe_equal(a, b) -> bool:
    try:
        return bool(a == b)
    except Exception:
        return False


_MISSING = object()


def _lookup(value, mapping: Dict[Any, Any]):
    """Return the mapped value for ``value`` or ``_MISSING`` if not mapped."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return _MISSING


def _map_value(value, mapping: Dict[Any, Any]):
    found = _lookup(value, mapping)
    if found is not _MISSING:
        return found
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping: Dict[Any, Any]):
    """Replace elements of ``data`` according to ``mapping`` in one pass.

    ``mapping`` is a dict of ``{old_value: new_value}``. Each element that
    exactly matches a key is replaced by its mapped value. Lists, tuples and
    dict values are processed element by element (nested structures included)
    and returned as the same kind. Dict keys are left unchanged. A single
    value is returned mapped (or unchanged if it has no mapping).

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _map_value(data, mapping)
