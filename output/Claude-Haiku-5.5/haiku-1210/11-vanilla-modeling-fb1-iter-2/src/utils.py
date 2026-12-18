"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from collections.abc import Mapping

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value):
    return isinstance(value, float) and math.isnan(value)


def _matches(value, target):
    """Equality check that does not treat booleans as numbers (and vice versa)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _transform(data, leaf):
    """Apply ``leaf`` to every non-container value inside ``data``.

    Lists and tuples are rebuilt with the same type; dict values are processed
    while keys are kept unchanged.
    """
    if isinstance(data, dict):
        return {key: _transform(value, leaf) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, leaf) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, leaf) for item in data)
    return leaf(data)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.
    Raises TypeError for non-numeric arguments (bool is rejected) and
    ValueError for NaN values.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects real numeric arguments")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Return a function ``add(x)`` that returns ``x + n``."""
    if not _is_number(n):
        raise TypeError("create_adder expects a real numeric argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__qualname__ = adder.__name__
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each distinct element of
    ``data``, keeping the original order. Unhashable elements are supported
    and compared by equality.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(_matches(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` with ``replacement`` inside a
    nested structure.

    - A list or tuple is processed element by element and returned with the
      same type.
    - A dict is processed value by value; keys are left unchanged.
    - A single value is returned as ``replacement`` if it matches ``target``,
      otherwise it is returned unchanged.
    """
    return _transform(
        data,
        lambda value: replacement if _matches(value, target) else value,
    )


def batch_map_replace(data, mapping):
    """Replace many values at once using ``mapping`` (a dict of old -> new).

    The mapping is applied in a single pass, so replacement values are not
    re-mapped. ``data`` may be a list, a dict (values are processed) or a single
    value, and the same kind of object is returned.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def leaf(value):
        for old, new in mapping.items():
            if _matches(value, old):
                return new
        return value

    return _transform(data, leaf)
