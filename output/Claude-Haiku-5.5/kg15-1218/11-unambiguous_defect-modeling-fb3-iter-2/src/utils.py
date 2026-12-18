"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""
from typing import Any, Callable, Dict, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_iterable(data: Any, func_name: str) -> None:
    """Ensure data is a list-like iterable (not str, bytes or dict)."""
    if isinstance(data, (str, bytes, dict)) or not hasattr(data, "__iter__"):
        raise TypeError(f"{func_name} expects a list-like iterable, got {type(data).__name__}")


def _values_equal(value: Any, target: Any) -> bool:
    """Equality check that does not treat bool and int/float as equal."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two numeric (int or float) arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], Any]) -> List:
    """Return a new list containing items for which condition(item) is truthy."""
    _check_iterable(data, "filter_data")
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("create_adder expects a numeric (int or float) argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data: Iterable) -> List:
    """Return unique elements of data, preserving first-occurrence order.

    Works for hashable and unhashable elements. Equality follows Python `==`
    semantics for the elements (so 1 and 1.0 are considered duplicates).
    """
    _check_iterable(data, "extract_unique")
    result: List = []
    seen = set()
    unhashable_seen: List = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == prev for prev in unhashable_seen):
                continue
            unhashable_seen.append(item)
        result.append(item)
    return result


def _replace_value(value: Any, target: Any, replacement: Any) -> Any:
    if isinstance(value, list):
        return [_replace_value(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace_value(v, target, replacement) for v in value)
    if isinstance(value, dict):
        return {k: _replace_value(v, target, replacement) for k, v in value.items()}
    if _values_equal(value, target):
        return replacement
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (only values are processed, keys are kept),
    or a single value. Nested lists, tuples and dicts are traversed.
    Returns the same kind of structure as the input.
    """
    return _replace_value(data, target, replacement)


def _lookup_mapping(value: Any, mapping: Dict) -> Any:
    for key, new_value in mapping.items():
        if _values_equal(value, key):
            return new_value
    return value


def _map_value(value: Any, mapping: Dict) -> Any:
    if isinstance(value, list):
        return [_map_value(v, mapping) for v in value]
    if isinstance(value, tuple):
        return tuple(_map_value(v, mapping) for v in value)
    if isinstance(value, dict):
        return {k: _map_value(v, mapping) for k, v in value.items()}
    return _lookup_mapping(value, mapping)


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping {old: new} in one pass.

    data may be a list, a dict (only values are processed, keys are kept),
    or a single value. Nested structures are traversed. Replacement values
    are not re-mapped, so chained mappings are not applied.
    Returns the same kind of structure as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects mapping to be a dict")
    return _map_value(data, mapping)
