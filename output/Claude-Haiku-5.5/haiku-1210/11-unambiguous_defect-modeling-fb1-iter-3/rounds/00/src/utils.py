"""Data processing utilities.

Provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import math
import numbers
from typing import Any, Callable, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _values_equal(a: Any, b: Any) -> bool:
    """Equality check that never raises (returns False on failure)."""
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if ``a < b``, 0 if ``a == b``, 1 if ``a > b``.

    Raises:
        TypeError: if either operand is not a real number (bools are rejected).
        ValueError: if either operand is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numeric operands")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable:
    """Create a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number. The returned function raises
            TypeError when called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder argument must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Hashable items are deduplicated with a set; unhashable items (such as
    lists or dicts) are deduplicated with an equality scan.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result: List[Any] = []
    seen = set()
    for item in items:
        try:
            hash(item)
        except TypeError:
            if item not in result:
                result.append(item)
            continue
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every element equal to ``target`` inside nested data.

    ``data`` may be a list, tuple, dict (values are processed, keys are kept)
    or a single value. The same kind of structure is returned. Matching
    elements are replaced by ``replacement`` and are not descended into.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _lookup(value, mapping: dict):
    """Return (found, mapped_value) for a value in a mapping, tolerating unhashables."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _map_value(value, mapping: dict):
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    found, mapped = _lookup(value, mapping)
    return mapped if found else value


def batch_map_replace(data, mapping):
    """Apply a whole ``mapping`` ({old: new}) to ``data`` in a single pass.

    ``data`` may be a list, tuple, dict (values are processed, keys are kept)
    or a single value; nested containers are processed recursively and the
    same kind of structure is returned. Each element is replaced at most once,
    so replacement values are never mapped again.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
