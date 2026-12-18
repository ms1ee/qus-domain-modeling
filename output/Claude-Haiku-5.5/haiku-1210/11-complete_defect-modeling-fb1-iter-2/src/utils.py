"""Data processing utilities.

Public API (see Interface specification):
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections.abc import Iterable
from numbers import Real
from typing import Any, Callable, Dict, List


def _check_real(value: Any, name: str) -> None:
    """Raise TypeError if *value* is not a real number (bools are rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _matches(value: Any, target: Any) -> bool:
    """Equality test used by replacement functions.

    bool values only match bool values so that True does not accidentally
    replace 1 and vice versa.
    """
    if isinstance(value, bool) or isinstance(target, bool):
        return isinstance(value, bool) and isinstance(target, bool) and value == target
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of *data* for which *condition(item)* is truthy.

    The original order is preserved and *data* is not modified.

    Raises:
        TypeError: if *data* is not iterable or *condition* is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number *n* to its argument.

    Raises:
        TypeError: if *n* is not a real number. The returned function raises
            TypeError when called with a non-numeric argument.
    """
    _check_real(n, "n")

    def adder(x):
        _check_real(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, in original order.

    Hashable elements are compared through a set; unhashable elements
    (e.g. lists or dicts) are compared by equality.

    Raises:
        TypeError: if *data* is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")

    seen_hashable = set()
    seen_unhashable: List[Any] = []
    result: List[Any] = []

    for item in data:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        else:
            if any(item == previous for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every occurrence of *target* inside nested data.

    Behaviour by input type:
        - dict: a new dict is returned; keys are kept, values are processed
          recursively.
        - list / tuple: a new list / tuple is returned with processed elements.
        - any other value: returns *replacement* if it equals *target*,
          otherwise returns the value unchanged.

    The input is never mutated.
    """
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _matches(data, target):
        return replacement
    return data


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
    if _is_hashable(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            return value
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of ``old -> new``.

    Behaviour by input type:
        - dict: a new dict is returned; keys are kept, values are mapped.
        - list / tuple: a new list / tuple is returned with mapped elements.
        - any other value: returns ``mapping[value]`` if present, else the
          value unchanged.

    Raises:
        TypeError: if *mapping* is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of old -> new values")
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    return _map_value(data, mapping)
