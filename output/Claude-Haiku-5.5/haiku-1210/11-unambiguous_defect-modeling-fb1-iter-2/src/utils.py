"""Core data processing utilities.

Provides the Data Processing Module of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

import numbers
from typing import Any, Callable, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _safe_equal(a: Any, b: Any) -> bool:
    """Equality check that never raises and keeps bool and int apart."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition: Callable[[Any], bool]) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` preserving first-occurrence order.

    Works for unhashable elements (e.g. lists or dicts) as well.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")

    result: List[Any] = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if not any(_safe_equal(item, existing) for existing in result):
                result.append(item)
    return result


def _replace_nested(value, target, replacement):
    """Recursively process containers; leaves are returned unchanged."""
    if isinstance(value, list):
        return [_replace_item(item, target, replacement) for item in value]
    if isinstance(value, dict):
        return {key: _replace_item(item, target, replacement) for key, item in value.items()}
    return value


def _replace_item(item, target, replacement):
    if _safe_equal(item, target):
        return replacement
    return _replace_nested(item, target, replacement)


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` with ``replacement`` recursively.

    - list: a new list is returned with each element processed.
    - dict: a new dict is returned; keys are kept, values are processed.
    - single value: returns ``replacement`` if it equals ``target``, else the value.

    The returned object has the same kind as ``data``.
    """
    if isinstance(data, (list, dict)):
        return _replace_nested(data, target, replacement)
    return _replace_item(data, target, replacement)


def _map_value(value, mapping: dict):
    if isinstance(value, (list, dict)):
        return _map_nested(value, mapping)
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable leaf values cannot be looked up in a mapping.
        pass
    return value


def _map_nested(value, mapping: dict):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return _map_value(value, mapping)


def _normalize_mappings(mapping) -> list:
    """Accept a single dict or a list/tuple of dicts (groups applied in order)."""
    if isinstance(mapping, dict):
        return [mapping]
    if isinstance(mapping, (list, tuple)) and all(isinstance(m, dict) for m in mapping):
        return list(mapping)
    raise TypeError("mapping must be a dict or a list/tuple of dicts")


def batch_map_replace(data, mapping):
    """Batch replace elements according to ``mapping``.

    ``mapping`` is a dict ``{old: new}``, or a list/tuple of such dicts
    representing multiple element groups which are applied in order.
    Each element is replaced at most once per group.

    - list: a new list is returned with each element mapped.
    - dict: a new dict is returned; keys are kept, values are mapped.
    - single value: returns the mapped value, or the value itself if unmapped.

    The returned object has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a dict or a list/tuple of dicts.
    """
    groups = _normalize_mappings(mapping)
    result = data
    for group in groups:
        result = _map_nested(result, group)
    return result
