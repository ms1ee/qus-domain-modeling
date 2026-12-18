"""Reusable data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from collections.abc import Callable, Iterable, Mapping
import math
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(a: Any, b: Any) -> bool:
    """Strict-ish equality: numbers compare by value, other types must match in type."""
    if _is_number(a) and _is_number(b):
        return a == b
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of ``data`` for which ``condition`` is truthy.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function ``f(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not numeric. The returned function raises
    TypeError if its argument is not numeric.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be an int or float")
        return x + n

    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` keeping first-occurrence order.

    Works with unhashable elements as well (falls back to equality checks).
    Raises TypeError if ``data`` is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    result: list = []
    seen_hashable: set = set()
    seen_unhashable: list = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_safe_eq(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _safe_eq(a: Any, b: Any) -> bool:
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, tuple, dict (values are processed, keys are kept)
    or a single value. The result has the same kind as the input. If an element
    (including a container) equals ``target``, it is replaced by ``replacement``.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(v, target, replacement) for v in data)
    return data


def _to_mapping(mapping) -> dict:
    """Normalize a mapping: a Mapping, or an iterable of (old, new) pairs."""
    if isinstance(mapping, Mapping):
        return dict(mapping)
    if isinstance(mapping, Iterable) and not isinstance(mapping, (str, bytes)):
        pairs: dict = {}
        for item in mapping:
            if not (isinstance(item, (tuple, list)) and len(item) == 2):
                raise TypeError("mapping pairs must be (old, new) 2-element sequences")
            pairs[item[0]] = item[1]
        return pairs
    raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")


def _lookup(value: Any, mapping: dict):
    """Return (found, new_value) for a value looked up in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _batch(data: Any, mapping: dict):
    if isinstance(data, dict):
        return {k: _batch(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_batch(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(_batch(v, mapping) for v in data)
    found, new_value = _lookup(data, mapping)
    return new_value if found else data


def batch_map_replace(data, mapping):
    """Replace many elements at once according to ``mapping``.

    ``mapping`` is a dict ``{old: new}`` (or an iterable of ``(old, new)`` pairs).
    All replacements are applied in a single pass, so replaced values are not
    replaced again. ``data`` may be a list, tuple, dict (values processed, keys
    kept) or a single value; the result has the same kind as the input.
    Raises TypeError for an invalid mapping.
    """
    normalized = _to_mapping(mapping)
    return _batch(data, normalized)
