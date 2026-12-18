"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import math
import numbers
from typing import Any, Callable, Iterable, List, Mapping


def _ensure_real(value: Any, name: str) -> None:
    """Validate that ``value`` is a non-boolean real number that is not NaN."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans are rejected).
        ValueError: if either argument is NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create and return a function ``f(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
        ValueError: if ``n`` is NaN.
    """
    _ensure_real(n, "n")

    def adder(x: Any) -> Any:
        return x + n

    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return the first occurrence of each distinct element, preserving order.

    Hashable items are tracked with a set; unhashable items fall back to
    equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result: List[Any] = []
    seen: set = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: compare by equality against collected results.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _equals(value: Any, target: Any) -> bool:
    """Safe equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def _transform(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively rebuild ``data`` applying ``leaf_fn`` to every non-container value.

    Dict keys are left untouched; only dict values are processed. Lists and
    tuples are rebuilt with the same type.
    """
    if isinstance(data, dict):
        return {key: _transform(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, leaf_fn) for item in data]
    if type(data) is tuple:
        return tuple(_transform(item, leaf_fn) for item in data)
    return leaf_fn(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed), a tuple, or
    a single value. The returned object has the same kind as the input.
    Containers themselves are traversed rather than compared against ``target``.
    """

    def leaf(value: Any) -> Any:
        return replacement if _equals(value, target) else value

    return _transform(data, leaf)


def _normalize_mapping(mapping: Any) -> dict:
    """Convert a mapping or an iterable of (old, new) pairs into a dict."""
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc


def batch_map_replace(data: Any, mapping: Any) -> Any:
    """Replace many elements in one pass using ``mapping`` (old -> new).

    Replacement is single-pass: a replaced value is never replaced again, so
    chained mappings such as ``{"a": "b", "b": "c"}`` map ``"a"`` to ``"b"``.
    ``data`` may be a list, a dict (only its values are processed), a tuple,
    or a single value. The returned object has the same kind as the input.
    """
    lookup = _normalize_mapping(mapping)

    def leaf(value: Any) -> Any:
        try:
            if value in lookup:
                return lookup[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping.
            pass
        return value

    return _transform(data, leaf)
