"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
from collections.abc import Callable, Iterable


def _is_number(value) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_iterable_data(value) -> bool:
    """Return True for non-string iterables."""
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes))


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for name, value in (("a", a), ("b", b)):
        if not _is_number(value):
            raise TypeError(f"{name} must be a number, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError(f"{name} must not be NaN")
    return (a > b) - (a < b)


def filter_data(data, condition) -> list:
    """Return a new list containing items for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not an iterable collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not _is_iterable_data(data):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises TypeError if ``n`` is not a number.
    """
    if not _is_number(n):
        raise TypeError(f"n must be a number, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"x must be a number, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of ``data`` in order of first occurrence.

    Works with unhashable elements (such as lists or dicts) using equality checks.
    Raises TypeError if ``data`` is not a non-string iterable.
    """
    if not _is_iterable_data(data):
        raise TypeError("data must be a non-string iterable")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            hash(item)
        except TypeError:
            if any(item == previous for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        else:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        result.append(item)
    return result


def _same_value(a, b) -> bool:
    """Equality that does not treat bool and int/float as interchangeable."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for odd __eq__ implementations
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - A list, tuple or dict is processed recursively and returned as the same kind.
    - For dicts, keys are kept unchanged and values are processed.
    - If a node equals ``target`` it is replaced as a whole (even if it is a container).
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


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping``.

    ``mapping`` is a dict of ``{old: new}`` pairs. Each matching element is replaced
    by its mapped value. Lists, tuples and dict values are processed recursively and
    returned as the same kind. Dict keys are kept unchanged.
    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")

    if isinstance(data, dict):
        return {key: batch_map_replace(value, mapping) for key, value in data.items()}

    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        # Unhashable value: it cannot be a mapping key, so fall through.
        pass

    if isinstance(data, list):
        return [batch_map_replace(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(batch_map_replace(item, mapping) for item in data)
    return data
