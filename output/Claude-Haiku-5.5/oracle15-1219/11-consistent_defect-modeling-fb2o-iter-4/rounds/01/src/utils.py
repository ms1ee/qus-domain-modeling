"""Core data processing utilities.

Functions:
    compare_numbers(a, b)                      -> -1 / 0 / 1
    filter_data(data, condition)               -> list
    create_adder(n)                            -> callable(x)
    extract_unique(data)                       -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)

Container handling for recursive_replace and batch_map_replace:
    * dict  -> values are processed, keys are left unchanged; returns a dict
    * list  -> every element is processed; returns a list
    * tuple -> every element is processed; returns a tuple
    * any other value is a leaf and is processed directly; returns the leaf
"""

import numbers
from decimal import Decimal
from typing import Any, Callable, Iterable, List


def _ensure_number(value: Any, name: str = "value") -> None:
    """Raise TypeError if value is not a real number (bool excluded)."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a real number, not bool")
    if not (isinstance(value, (numbers.Real, Decimal))):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_number(a, "a")
    _ensure_number(b, "b")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    The original data is not modified. Raises TypeError if condition is not callable
    or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create and return a function that adds n to its argument."""
    _ensure_number(n, "n")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Deduplicate data, keeping the first occurrence of each distinct element.

    The original order of first occurrences is preserved. For example,
    [1, 2, 2, 3, 1] -> [1, 2, 3]. The original data is not modified.
    Unhashable elements are supported through equality-based comparison.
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
        except TypeError:
            # Unhashable element: fall back to equality against kept results.
            if any(item == kept for kept in result):
                continue
        result.append(item)
    return result


def _transform(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively apply leaf_fn to every non-container value in data."""
    if isinstance(data, dict):
        return {k: _transform(v, leaf_fn) for k, v in data.items()}
    if isinstance(data, list):
        return [_transform(v, leaf_fn) for v in data]
    if isinstance(data, tuple):
        return tuple(_transform(v, leaf_fn) for v in data)
    return leaf_fn(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target with replacement.

    Works on nested lists, tuples and dicts (dict values are processed).
    Returns the same kind of structure as the input. A single value is
    returned as replacement if it equals target, otherwise unchanged.
    """

    def leaf(value: Any) -> Any:
        return replacement if value == target else value

    return _transform(data, leaf)


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Replace values according to a mapping of {old_value: new_value}.

    Works on nested lists, tuples and dicts (dict values are processed).
    Returns the same kind of structure as the input. Values not present in
    mapping (or unhashable values) are left unchanged.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old: new}")

    def leaf(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable leaf cannot be a mapping key.
            pass
        return value

    return _transform(data, leaf)
