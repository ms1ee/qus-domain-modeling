"""Data processing utilities for the localized data processing platform.

Every function here is pure with respect to its inputs (it never mutates the
data it receives) and uses only the Python standard library.
"""

import math
import numbers
from typing import Any, Callable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _safe_equals(left: Any, right: Any) -> bool:
    """Compare two values for equality without propagating exceptions."""
    try:
        return bool(left == right)
    except Exception:
        return False


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if ``a < b``, 0 if ``a == b``, 1 if ``a > b``.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN, which has no ordering.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers (bool is not accepted)")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    The original ``data`` is not modified. To drop the items that match a
    criterion (e.g. log lines to remove), pass a condition that negates it.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number (bool is rejected).
    """
    if not _is_real_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the distinct elements of ``data`` in order of first occurrence.

    Each distinct value appears exactly once in the result, and the original
    order of first appearance is preserved. Duplicate occurrences after the
    first are dropped. Works for hashable and unhashable elements alike.
    The input is not mutated.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    items = list(data)
    result: List[Any] = []
    seen_hashable = set()
    for item in items:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        else:
            # Unhashable elements: compare by equality against kept results.
            if any(_safe_equals(item, kept) for kept in result):
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - ``data`` may be a list, a dict or a single value.
    - Nested lists and dicts are traversed recursively.
    - For dicts, only values are processed; keys are left unchanged.
    - A nested element equal to ``target`` is replaced as a whole.
    - The result has the same kind as ``data`` (list -> list, dict -> dict,
      single value -> single value). The input is not mutated.
    """

    def _walk(value):
        if isinstance(value, list):
            return [_visit(item) for item in value]
        if isinstance(value, dict):
            return {key: _visit(item) for key, item in value.items()}
        return value

    def _visit(item):
        if _safe_equals(item, target):
            return replacement
        return _walk(item)

    if isinstance(data, (list, dict)):
        return _walk(data)
    return replacement if _safe_equals(data, target) else data


def batch_map_replace(data, mapping):
    """Map each element of ``data`` through ``mapping`` in one pass.

    - ``mapping`` is a dict of ``old -> new`` pairs.
    - ``data`` may be a list, a dict or a single value. Nested lists and dicts
      are traversed recursively; dict keys are left unchanged.
    - Values not present in ``mapping`` are returned unchanged.
    - The result has the same kind as ``data``. The input is not mutated.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def _map_one(value):
        if _is_hashable(value):
            return mapping.get(value, value)
        for key, new_value in mapping.items():
            if _safe_equals(value, key):
                return new_value
        return value

    def _walk(value):
        if isinstance(value, list):
            return [_visit(item) for item in value]
        if isinstance(value, dict):
            return {key: _visit(item) for key, item in value.items()}
        return _map_one(value)

    def _visit(item):
        if isinstance(item, (list, dict)):
            return _walk(item)
        return _map_one(item)

    return _walk(data)
