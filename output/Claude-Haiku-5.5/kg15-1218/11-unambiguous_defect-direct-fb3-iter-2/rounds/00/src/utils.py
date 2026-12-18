"""Data processing utilities.

Provides the core data processing functions used by the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement, and batch mapping/replacement.
"""

import numbers
from typing import Any, Callable, Dict, List


def _validate_number(value: Any, name: str) -> None:
    """Raise TypeError/ValueError if value is not a usable real number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and value != value:  # NaN check
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool excluded).
        ValueError: if either argument is NaN.
    """
    _validate_number(a, "a")
    _validate_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Any, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number (bool excluded).
        ValueError: if n is NaN.
    """
    _validate_number(n, "n")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Any) -> list:
    """Return the unique elements of data, preserving first-occurrence order.

    Hashable elements are tracked with a set for O(1) lookups; unhashable
    elements (e.g. lists, dicts) are compared by equality.

    Raises:
        TypeError: if data is None or not iterable.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result: list = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if not any(existing == item for existing in result):
                result.append(item)
    return result


def _matches(value: Any, target: Any) -> bool:
    """Equality check that does not confuse booleans with integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every element equal to target with replacement.

    - A list returns a list with each element processed.
    - A tuple returns a tuple with each element processed.
    - A dict returns a dict whose values are processed (keys are kept as-is).
    - Any other value is returned as replacement if it matches target,
      otherwise unchanged.

    The replacement value itself is not searched further.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
    """Return mapping[value] if value is a mapping key, otherwise value itself."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return value


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace elements found in mapping with their mapped values in one pass.

    - A list returns a list with each element mapped.
    - A dict returns a dict whose values are mapped (keys are kept as-is).
    - Any other value is returned mapped (or unchanged if not in mapping).

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    return _map_value(data, mapping)
