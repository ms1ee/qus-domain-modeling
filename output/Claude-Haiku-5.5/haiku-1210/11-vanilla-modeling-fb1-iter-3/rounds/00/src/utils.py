"""Data processing utilities for the local data processing and testing platform.

Each public function is intentionally small, free of third-party dependencies,
and validates its inputs so that misuse fails fast with a clear error.
"""

import numbers
from typing import Any, Callable, Dict, Iterable, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]

# Sentinel used to signal "no mapping found" without confusing it with None.
_MISSING = object()


def _ensure_real(value: Any, name: str) -> None:
    """Raise TypeError unless value is a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _equals(a: Any, b: Any) -> bool:
    """Equality check that never raises, even for exotic objects."""
    try:
        return bool(a == b)
    except Exception:
        return a is b


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Args:
        data: any iterable of items.
        condition: a callable taking one item and returning a truthy value.

    Returns:
        A new list containing the items that satisfy the condition, in order.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds ``n`` to its argument.

    Args:
        n: a real number to be added.

    Returns:
        A callable ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number (bool is rejected).
    """
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Hashable elements are tracked with a set (O(1) lookups). Unhashable
    elements (such as lists or dicts) fall back to equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []

    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: compare by equality.
            if any(_equals(item, existing) for existing in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` inside nested data.

    Behaviour depends on the type of ``data``:
        * a list: a new list is returned with each element processed;
        * a tuple: a new tuple is returned with each element processed;
        * a dict: a new dict is returned with the keys unchanged and each
          value processed;
        * any other value: returned as ``replacement`` if it equals
          ``target``, otherwise returned unchanged.

    The original input is never mutated.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def _normalize_mapping(mapping) -> Dict[Any, Any]:
    """Accept a dict or an iterable of (old, new) pairs and return a dict."""
    if isinstance(mapping, dict):
        return mapping
    try:
        return dict(mapping)
    except (TypeError, ValueError):
        raise TypeError(
            "mapping must be a dict or an iterable of (old, new) pairs"
        ) from None


def _lookup(value: Any, mapping: Dict[Any, Any]) -> Any:
    """Return mapping[value] if present (by hash or equality), else _MISSING."""
    try:
        if value in mapping:
            return mapping[value]
        return _MISSING
    except TypeError:
        # Unhashable value: fall back to equality comparison.
        for key, new_value in mapping.items():
            if _equals(value, key):
                return new_value
        return _MISSING


def batch_map_replace(data, mapping):
    """Replace many values at once according to ``mapping``.

    Behaviour depends on the type of ``data``:
        * a list: a new list is returned with each element processed;
        * a tuple: a new tuple is returned with each element processed;
        * a dict: a new dict is returned with the keys unchanged and each
          value processed;
        * any other value: replaced by ``mapping[value]`` when present,
          otherwise returned unchanged.

    Replacement is single-pass: values produced by the mapping are not
    mapped again.

    Args:
        data: a list, dict, tuple or single value.
        mapping: a dict of old -> new values, or an iterable of (old, new) pairs.

    Raises:
        TypeError: if ``mapping`` cannot be interpreted as a mapping.
    """
    mapping_dict = _normalize_mapping(mapping)
    return _batch_map(data, mapping_dict)


def _batch_map(data, mapping: Dict[Any, Any]):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    replaced = _lookup(data, mapping)
    return data if replaced is _MISSING else replaced
