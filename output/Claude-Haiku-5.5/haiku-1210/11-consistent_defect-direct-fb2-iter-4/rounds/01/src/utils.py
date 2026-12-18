"""Core data processing utilities.

Provides numeric comparison, conditional filtering, adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

import math
from collections import Counter
from collections.abc import Iterable
from numbers import Real


def _is_real(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric arguments and ValueError for NaN.
    """
    if not _is_real(a) or not _is_real(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    Raises TypeError if ``data`` is not an iterable (strings/bytes excluded)
    or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_real(n):
        raise TypeError("n must be a real numeric value")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the distinct elements of ``data`` in original order.

    The first occurrence of each distinct element is kept; later duplicates
    are dropped. Works for both hashable and unhashable elements.
    The input is not modified.
    """
    items = list(data)
    try:
        seen = set()
        result = []
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Fallback for unhashable elements: use equality comparisons.
        result = []
        for item in items:
            if not any(item == kept for kept in result):
                result.append(item)
        return result


def recursive_replace(data, target, replacement):
    """Recursively replace ``target`` with ``replacement`` in nested data.

    - list / tuple: a new container of the same kind is returned with each
      element processed recursively.
    - dict: a new dict is returned; keys are kept, values are processed.
    - any other value: replaced by ``replacement`` if it equals ``target``.

    The input is not modified.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return replacement if _equals(data, target) else data


def batch_map_replace(data, mapping):
    """Replace elements in ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict of ``{old_value: new_value}``. Each leaf element
    found as a key in ``mapping`` is replaced by its value; other elements
    are kept unchanged. Containers (list, tuple, dict values) are processed
    recursively and returned with the same kind. The input is not modified.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: fall back to equality search.
        for key, new_value in mapping.items():
            if _equals(key, value):
                return new_value
    return value


def _equals(a, b):
    """Equality check that never raises and always returns a bool."""
    try:
        return bool(a == b)
    except Exception:
        return False
