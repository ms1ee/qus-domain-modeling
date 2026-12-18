"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
import numbers
from typing import Any, Callable, Iterable


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(f"compare_numbers expects real numbers, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not accept NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> list:
    """Return a list of items for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number. The returned function raises
            TypeError when called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder expects a real number, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"adder expects a real number, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return unique elements of ``data`` in order of first occurrence.

    Works with hashable and unhashable elements. Equality follows Python
    semantics for set membership for hashable items and ``==`` for others.
    """
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element (e.g. list or dict)
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _is_match(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _rebuild_namedtuple(original: tuple, items: list) -> tuple:
    """Rebuild a tuple, preserving namedtuple type when applicable."""
    if hasattr(original, "_fields"):
        return type(original)(*items)
    return tuple(items)


def _transform(data: Any, leaf: Callable[[Any], Any]) -> Any:
    """Recursively traverse lists, tuples and dict values, applying ``leaf``
    to every non-container value. The container kind is preserved.
    """
    if isinstance(data, list):
        return [_transform(item, leaf) for item in data]
    if isinstance(data, tuple):
        return _rebuild_namedtuple(data, [_transform(item, leaf) for item in data])
    if isinstance(data, dict):
        return {key: _transform(value, leaf) for key, value in data.items()}
    return leaf(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Replace every occurrence of ``target`` with ``replacement`` recursively.

    ``data`` may be a list, tuple, dict (only values are processed) or a single
    value. Nested containers are traversed; scalar values equal to ``target``
    are replaced. The original input is not modified; the same kind of
    structure is returned.
    """
    return _transform(data, lambda value: replacement if _is_match(value, target) else value)


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Replace values in ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict of ``{old: new}``. Each scalar value found in ``data``
    that matches a key is replaced by the corresponding value. Replacements are
    not chained (a replaced value is not mapped again).

    ``data`` may be a list, tuple, dict (only values are processed) or a single
    value. The same kind of structure is returned.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value: Any) -> Any:
        for old, new in mapping.items():
            if _is_match(value, old):
                return new
        return value

    return _transform(data, leaf)
