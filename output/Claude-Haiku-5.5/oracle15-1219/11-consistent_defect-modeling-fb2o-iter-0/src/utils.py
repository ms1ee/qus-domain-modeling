"""Data processing utilities.

Provides the data processing module functions:
    compare_numbers, filter_data, create_adder, extract_unique,
    recursive_replace, batch_map_replace.
"""

import math
from numbers import Real
from typing import Any, Callable, Dict, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_real(value: Any) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_real(value: Any, name: str) -> None:
    if not _is_real(value):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def _check_sequence(data: Any, name: str) -> None:
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"{name} must be a list or tuple, got {type(data).__name__}")


def _is_container(value: Any) -> bool:
    return isinstance(value, (list, tuple, dict))


def _map_children(data: Any, fn: Callable[[Any], Any]) -> Any:
    """Apply fn to the children of a container, preserving its kind.

    For dicts only values are processed; keys are kept unchanged.
    """
    if isinstance(data, dict):
        return {key: fn(value) for key, value in data.items()}
    if isinstance(data, list):
        return [fn(item) for item in data]
    if isinstance(data, tuple):
        return tuple(fn(item) for item in data)
    raise TypeError(f"Unsupported container type: {type(data).__name__}")


def _equals(value: Any, target: Any) -> bool:
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a: Real, b: Real) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: List[Any], condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if data is not a list/tuple or condition is not callable.
    """
    _check_sequence(data, "data")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n: Real) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument."""
    _check_real(n, "n")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: List[Any]) -> List[Any]:
    """Return the distinct elements of data, keeping the first occurrence
    of each element and the original order (order-preserving deduplication).

    Works for hashable and unhashable elements.
    Raises TypeError if data is not a list/tuple.
    """
    _check_sequence(data, "data")
    try:
        seen = set()
        result: List[Any] = []
        for item in data:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Unhashable elements: fall back to equality-based comparison.
        result = []
        for item in data:
            if not any(_equals(item, existing) for existing in result):
                result.append(item)
        return result


def _replace_value(value: Any, target: Any, replacement: Any) -> Any:
    if _equals(value, target):
        return replacement
    if _is_container(value):
        return _map_children(value, lambda v: _replace_value(v, target, replacement))
    return value


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (only values are processed), a tuple, or a
    single value. The returned object has the same kind as data.
    """
    if _is_container(data):
        return _map_children(data, lambda v: _replace_value(v, target, replacement))
    return _replace_value(data, target, replacement)


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace elements according to mapping (old value -> new value) in batch.

    Nested lists, tuples and dict values are processed recursively. Dict keys
    are never changed. data may be a list, a dict, a tuple, or a single value,
    and the returned object has the same kind as data.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")

    def _map_value(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable values cannot be mapping keys.
            pass
        if _is_container(value):
            return _map_children(value, _map_value)
        return value

    if _is_container(data):
        return _map_children(data, _map_value)
    return _map_value(data)
