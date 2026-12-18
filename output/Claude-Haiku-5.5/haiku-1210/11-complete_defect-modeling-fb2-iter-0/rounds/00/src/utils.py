"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real
from typing import Any, Callable, Iterable, List, Mapping


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> List[Any]:
    """Return a new list containing the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("addend must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.addend = n
    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return unique elements of data, keeping the first occurrence order.

    Works for hashable and unhashable elements alike.
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in data:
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


def _same_value(value: Any, target: Any) -> bool:
    """Equality that does not treat booleans and integers as equal."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list  -> returns a new list with processed elements
    - tuple -> returns a new tuple with processed elements
    - dict  -> returns a new dict whose values are processed (keys untouched)
    - other -> returns replacement if it matches target, otherwise the value itself

    The input is not modified.
    """
    if _same_value(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _lookup(value: Any, mapping: Mapping) -> Any:
    """Return (found, mapped_value) for a single value."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values cannot be mapping keys.
        pass
    return False, value


def _map_value(data: Any, mapping: Mapping) -> Any:
    found, mapped = _lookup(data, mapping)
    if found:
        return mapped
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    return data


def batch_map_replace(data, mapping):
    """Replace elements according to mapping (old -> new), in bulk.

    - list  -> returns a new list with each element mapped
    - tuple -> returns a new tuple with each element mapped
    - dict  -> returns a new dict whose values are mapped (keys untouched)
    - other -> returns mapping[data] if present, otherwise data itself

    Nested lists, tuples and dicts are processed recursively.
    The input is not modified.

    Raises:
        TypeError: if mapping is not a dict-like object.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dictionary")
    return _map_value(data, mapping)
