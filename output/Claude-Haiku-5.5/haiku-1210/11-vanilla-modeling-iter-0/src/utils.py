"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from numbers import Real
from typing import Any, Callable, Dict, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n: Real) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return unique elements of data in order of first occurrence.

    Works with unhashable elements (e.g. lists or dicts) by falling back
    to equality comparison for them.

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _transform_leaves(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively rebuild a nested structure, applying leaf_fn to non-container values.

    Lists stay lists, tuples stay tuples, and dict values are processed
    while dict keys are kept unchanged.
    """
    if isinstance(data, list):
        return [_transform_leaves(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform_leaves(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform_leaves(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (its values are processed, keys are kept),
    or a single value. The return value has the same kind as the input.
    Container values (list, tuple, dict) are traversed rather than replaced,
    so only scalar elements are matched against target.
    """

    def leaf(value: Any) -> Any:
        try:
            matched = value == target
        except Exception:
            matched = False
        return replacement if matched is True else value

    return _transform_leaves(data, leaf)


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace elements of data according to mapping (old value -> new value).

    data may be a list, a dict (its values are processed, keys are kept),
    or a single value. The return value has the same kind as the input.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value: fall back to equality search over the mapping.
            for old, new in mapping.items():
                if value == old:
                    return new
        return value

    return _transform_leaves(data, leaf)
