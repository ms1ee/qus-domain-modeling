"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, and recursive / batch replacement helpers.
"""

import math
from numbers import Real


def _check_number(value, name):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"'{name}' must be a real number, got {type(value).__name__}")


def _safe_equals(a, b):
    """Equality check that never propagates comparison exceptions."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN (no ordering is defined).
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a list of items from ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("'condition' must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("'data' must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` preserving first-occurrence order.

    Hashable and unhashable elements are both supported. Unhashable elements
    are deduplicated by equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("'data' must be iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_safe_equals(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` within ``data``.

    - If a node equals ``target`` it is replaced by ``replacement``.
    - Lists, tuples and dict values are processed recursively; the returned
      object has the same kind as the input. Dict keys are left unchanged.
    - Any other value is returned as-is when it does not match ``target``.
    """
    if _safe_equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in one pass.

    - Each element that is a key of ``mapping`` is replaced by its mapped value.
    - Lists, tuples and dict values are processed recursively; the returned
      object has the same kind as the input. Dict keys are left unchanged.
    - Unmatched values are returned unchanged.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("'mapping' must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping; fall through.
        pass

    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value
