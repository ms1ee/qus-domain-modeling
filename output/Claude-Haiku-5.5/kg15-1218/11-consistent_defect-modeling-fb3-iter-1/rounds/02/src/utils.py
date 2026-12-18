"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Callable, Iterable, Mapping
from typing import Any


def _ensure_number(value: Any, name: str) -> None:
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_number(a, "a")
    _ensure_number(b, "b")
    if isinstance(a, float) and math.isnan(a):
        raise ValueError("a must not be NaN")
    if isinstance(b, float) and math.isnan(b):
        raise ValueError("b must not be NaN")
    return int(a > b) - int(a < b)


def filter_data(data, condition: Callable[[Any], Any]) -> list:
    """Return the items of data for which condition(item) is truthy.

    Items for which the condition returns a falsy value are dropped.
    Raises TypeError if data is not an iterable collection or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable collection")
    return [item for item in data if bool(condition(item))]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function that adds the fixed number n to its argument."""
    _ensure_number(n, "n")

    def adder(x):
        _ensure_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data) -> list:
    """Return the distinct elements of data, each at its first occurrence, in original order.

    Duplicates after the first occurrence are removed, so the result contains
    every distinct value exactly once while preserving the original order.
    Works with unhashable elements (compared by equality).
    Raises TypeError if data is not iterable.
    """
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable collection")
    items = list(data)
    result: list = []
    try:
        seen: set = set()
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Unhashable elements: fall back to equality-based comparison.
        result = []
        for item in items:
            if not any(item == kept for kept in result):
                result.append(item)
        return result


def _safe_equals(node, target) -> bool:
    try:
        return bool(node == target)
    except Exception:
        return False


def _rebuild(node, replace_one: Callable[[Any], tuple[bool, Any]]):
    """Walk a nested structure, replacing nodes where replace_one reports a match.

    replace_one(node) returns (True, new_value) on match, (False, None) otherwise.
    Matched nodes are replaced and not descended into. Containers keep their kind.
    """
    matched, new_value = replace_one(node)
    if matched:
        return new_value
    if isinstance(node, list):
        return [_rebuild(item, replace_one) for item in node]
    if isinstance(node, tuple):
        return tuple(_rebuild(item, replace_one) for item in node)
    if isinstance(node, dict):
        return {key: _rebuild(value, replace_one) for key, value in node.items()}
    return node


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (values are processed, keys are kept), tuple,
    or a single value. The returned value has the same kind as the input.
    """

    def replace_one(node):
        if _safe_equals(node, target):
            return True, replacement
        return False, None

    return _rebuild(data, replace_one)


def batch_map_replace(data, mapping: Mapping):
    """Replace elements according to mapping (old value -> new value) in one pass.

    Replacements are not chained: a replaced value is not looked up again.
    data may be a list, a dict (values are processed, keys are kept), tuple,
    or a single value. The returned value has the same kind as the input.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def replace_one(node):
        try:
            if node in mapping:
                return True, mapping[node]
        except TypeError:
            # Unhashable node cannot be a mapping key.
            pass
        return False, None

    return _rebuild(data, replace_one)
