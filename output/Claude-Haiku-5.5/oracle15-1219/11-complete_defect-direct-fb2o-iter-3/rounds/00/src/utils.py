"""Data processing utilities.

Provides the core data processing functions used by the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import numbers
from typing import Any, Callable, Dict, Hashable, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True if value is a real number (bool is excluded)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_hashable(value: Any) -> bool:
    """Return True if value can be used as a dictionary key or set member."""
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _is_nan(value: Any) -> bool:
    """Return True if value is a floating point NaN."""
    return value != value


def _values_equal(a: Any, b: Any) -> bool:
    """Equality that does not treat bool and int/float as interchangeable."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_real_number(value):
            raise TypeError(
                f"compare_numbers expects real numbers, got {type(value).__name__}"
            )
        if _is_nan(value):
            raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], bool]) -> List:
    """Return a new list containing only the items for which condition is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError(f"create_adder expects a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable) -> List:
    """Return unique elements of data in order of first occurrence.

    Hashable elements are tracked with a set for speed; unhashable elements
    (such as lists or dicts) are compared by equality.

    Raises:
        TypeError: if data is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    result: List = []
    seen_hashable = set()
    seen_unhashable: List = []
    for item in data:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        else:
            if any(_values_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    Behaviour:
        - list  -> returns a new list with each element processed.
        - tuple -> returns a new tuple with each element processed.
        - dict  -> returns a new dict; keys are kept, values are processed.
        - other -> returns replacement if equal to target, else the value itself.

    If a container itself equals target, it is replaced as a whole.
    The replacement value is inserted as-is (it is not recursed into).
    The input object is never modified.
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


def batch_map_replace(data, mapping: Dict[Hashable, Any]):
    """Replace values according to a mapping dictionary in batch.

    mapping is a dict of {old_value: new_value}. Every leaf value of data
    that is a key in mapping is replaced by its mapped value.

    Behaviour mirrors recursive_replace:
        - list  -> returns a new list.
        - tuple -> returns a new tuple.
        - dict  -> returns a new dict; keys are kept, values are processed.
        - other -> mapped value if present in mapping, else the value itself.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping: Dict[Hashable, Any]):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if _is_hashable(data):
        for old, new in mapping.items():
            if _values_equal(data, old):
                return new
    return data
