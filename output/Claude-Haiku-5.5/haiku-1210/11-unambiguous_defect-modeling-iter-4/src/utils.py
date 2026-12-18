"""Data processing utilities.

Provides the six core processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from __future__ import annotations

import numbers
from collections.abc import Iterable, Mapping
from typing import Any, Callable, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers (int, float, Fraction, ...) excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _ensure_iterable(data: Any, name: str) -> None:
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable, got {type(data).__name__}")


def _equal(value: Any, target: Any) -> bool:
    """Safe equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive
        return False


def _transform(value: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Apply ``leaf_fn`` to every non-container element of a nested structure.

    Lists, tuples and dicts are rebuilt with the same kind; dict keys are kept
    unchanged and only dict values are processed.
    """
    if isinstance(value, list):
        return [_transform(item, leaf_fn) for item in value]
    if isinstance(value, tuple):
        return tuple(_transform(item, leaf_fn) for item in value)
    if isinstance(value, dict):
        return {key: _transform(item, leaf_fn) for key, item in value.items()}
    return leaf_fn(value)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    return (a > b) - (a < b)


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> list:
    """Return a new list with the items for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    _ensure_iterable(data, "data")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number. The returned function raises
            TypeError when called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires an int or float argument")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("adder requires an int or float argument")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Works with unhashable elements (such as dicts or lists) by falling back to
    equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    _ensure_iterable(data, "data")
    seen_hashable = set()
    result: List[Any] = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: compare by equality against kept results.
            if any(_equal(item, kept) for kept in result):
                continue
        result.append(item)
    return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of ``target`` inside ``data``.

    - list / tuple / dict containers are traversed recursively and rebuilt
      with the same kind. Dict keys are not changed; dict values are processed.
    - any other value equal to ``target`` is replaced by ``replacement``.
    - the original input is never mutated.
    """
    return _transform(
        data,
        lambda value: replacement if _equal(value, target) else value,
    )


def batch_map_replace(data: Any, mapping: Mapping) -> Any:
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` maps old values to new values. Containers (list, tuple, dict)
    are traversed recursively and rebuilt with the same kind; dict keys are not
    changed and dict values are processed. Elements not present in ``mapping``
    are returned unchanged.

    Raises:
        TypeError: if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like Mapping")

    def leaf(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _transform(data, leaf)
