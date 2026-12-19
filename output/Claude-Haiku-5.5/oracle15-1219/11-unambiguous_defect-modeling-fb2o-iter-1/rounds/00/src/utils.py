"""Core data processing utilities.

Provides:
- compare_numbers: universal numeric comparison (-1, 0, 1)
- filter_data: condition-based filtering of data lists
- create_adder: generator of addition functions
- extract_unique: order-preserving unique element extraction
- recursive_replace: recursive element replacement in nested structures
- batch_map_replace: batch mapping/replacement driven by a mapping dict
"""

import math
import numbers
from collections.abc import Iterable, Mapping

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _ensure_real(value, name):
    """Validate that value is a real number (bool is rejected) and not NaN."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"'{name}' must be a real number, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"'{name}' must not be NaN")
    return value


def _ensure_collection(data, name="data"):
    """Validate that data is an iterable collection (strings/bytes excluded)."""
    if isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Iterable):
        raise TypeError(
            f"'{name}' must be an iterable collection, got {type(data).__name__}"
        )


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bools are rejected).
        ValueError: if either argument is NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable collection (for dicts, the keys are iterated).
        condition: a callable taking one item and returning a truthy/falsy value.

    Returns:
        A new list with the retained items, in original order.

    Raises:
        TypeError: if data is not an iterable collection or condition is not callable.
    """
    _ensure_collection(data)
    if not callable(condition):
        raise TypeError("'condition' must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds the fixed number n to its argument.

    Args:
        n: a real number (bool and NaN are rejected).

    Returns:
        A callable add(x) -> x + n. The argument x must also be a real number.
    """
    _ensure_real(n, "n")

    def adder(x):
        _ensure_real(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return the unique elements of data, preserving first-occurrence order.

    Hashable items are tracked with a set; unhashable items fall back to an
    equality-based check so that any iterable collection can be deduplicated.

    Returns:
        A new list containing each distinct element once.

    Raises:
        TypeError: if data is not an iterable collection.
    """
    _ensure_collection(data)
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to linear equality check.
            if item in result:
                continue
        result.append(item)
    return result


def _matches(value, target):
    """Safely check whether value equals target."""
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    Behaviour by input type:
        - list: returns a new list with each element processed recursively.
        - tuple: returns a new tuple with each element processed recursively.
        - dict: returns a new dict; keys are kept unchanged, values are processed.
        - any other value: returns replacement if it equals target, else the value.

    The replacement value is inserted as-is and is not recursed into.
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


def _map_value(value, mapping):
    """Return mapping[value] if value is a key of mapping, otherwise value."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to a mapping of old -> new values.

    Each element is replaced in a single pass (no chained replacement), so
    mapping {1: 2, 2: 3} turns 1 into 2, not 3.

    Behaviour by input type:
        - list: returns a new list with mapped elements.
        - tuple: returns a new tuple with mapped elements.
        - dict: returns a new dict; keys are kept, values are mapped.
        - any other value: returns the mapped value (or the value itself).

    Raises:
        TypeError: if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(
            f"'mapping' must be a mapping, got {type(mapping).__name__}"
        )
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    return _map_value(data, mapping)
