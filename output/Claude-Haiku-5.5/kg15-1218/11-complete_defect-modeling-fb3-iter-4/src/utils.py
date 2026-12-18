"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping
replacement.
"""

import math
from typing import Any, Callable, Iterable, List, Tuple

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _to_list(data: Any) -> List[Any]:
    """Convert an iterable input into a list, validating its type."""
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        return list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two numeric (int or float) arguments")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> list:
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _to_list(data)
    return [item for item in items if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("create_adder requires a numeric (int or float) argument")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("adder argument must be numeric (int or float)")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return unique elements keeping the order of their first occurrence.

    Hashable elements are tracked in a set; unhashable elements (such as
    lists or dicts) are tracked with a linear equality check.
    """
    items = _to_list(data)
    result: list = []
    seen_hashable = set()
    seen_unhashable: list = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _transform(data: Any, resolve: Callable[[Any], Tuple[bool, Any]]) -> Any:
    """Walk nested data and replace nodes for which resolve() reports a match.

    resolve(value) returns (found, new_value). If found, the node is replaced
    by new_value and not descended into. Otherwise dict values, list items and
    tuple items are processed recursively; dict keys are left unchanged.
    Other values are returned as-is.
    """
    found, new_value = resolve(data)
    if found:
        return new_value
    if isinstance(data, dict):
        return {key: _transform(value, resolve) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, resolve) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, resolve) for item in data)
    return data


def _equal(value: Any, target: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (only its values are processed), a tuple, or a
    single value. The returned object has the same kind as the input.
    """

    def resolve(value: Any) -> Tuple[bool, Any]:
        if _equal(value, target):
            return True, replacement
        return False, None

    return _transform(data, resolve)


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Replace elements in data according to mapping in a single pass.

    mapping is a dict of {old_value: new_value}. Each matching element in a
    list, each matching dict value and the matching single value is replaced.
    Replacements are not chained: a replaced value is not mapped again.
    Nested containers are processed recursively. Dict keys are left unchanged.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def resolve(value: Any) -> Tuple[bool, Any]:
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of mapping.
            pass
        return False, None

    return _transform(data, resolve)
