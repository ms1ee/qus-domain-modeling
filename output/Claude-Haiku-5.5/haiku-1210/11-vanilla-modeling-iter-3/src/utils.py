"""Data processing utilities for the localized data processing platform.

Each public function is a self-contained operation that validates its inputs
and raises TypeError / ValueError for invalid arguments.
"""

import numbers
from collections.abc import Mapping
from decimal import Decimal

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value):
    """Return True for real numeric values (bool is excluded on purpose)."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (numbers.Real, Decimal))


def _check_number(value, name):
    if not _is_number(value):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _values_equal(a, b):
    """Equality that does not treat bool and int/float 0/1 as the same value."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of the unique elements of ``data`` in first-occurrence order.

    Works for hashable and unhashable elements alike.
    """
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to linear equality check.
            if item in result:
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - list / tuple: each element is processed; the same container kind is returned.
    - dict: each value is processed (keys are left untouched); a dict is returned.
    - any other value: returned as ``replacement`` if it equals ``target``,
      otherwise returned unchanged.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return replacement if _values_equal(data, target) else data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict (or other Mapping) of ``old_value -> new_value``.
    Structures are handled the same way as in ``recursive_replace``:
    lists and tuples keep their kind, dict values are processed and keys are
    left untouched. Replacements are not chained: a mapped value is not
    looked up again.

    Raises TypeError if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like Mapping")

    def _map_scalar(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    def _walk(node):
        if isinstance(node, dict):
            return {key: _walk(value) for key, value in node.items()}
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, tuple):
            return tuple(_walk(item) for item in node)
        return _map_scalar(node)

    return _walk(data)
