"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement and batch mapping.
Standard library only.
"""

import numbers


def _is_real(value):
    return isinstance(value, numbers.Real)


def _safe_equals(a, b):
    """Equality check that never raises (returns False on failure)."""
    try:
        result = a == b
        if isinstance(result, bool):
            return result
        return bool(result)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN (no ordering is defined).
    """
    if not _is_real(a) or not _is_real(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = "add_{}".format(n)
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works with unhashable elements as well (falls back to equality checks).

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to linear equality search
            if any(_safe_equals(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - If data equals target, replacement is returned.
    - A list or tuple has each element processed; the same kind is returned.
    - A dict has each value processed (keys are kept); a dict is returned.
    - Any other value is returned unchanged.
    """
    if _safe_equals(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def batch_map_replace(data, mapping):
    """Replace values according to a mapping dictionary, in batch.

    - A single value found as a key in mapping is replaced by its mapped value.
    - A list or tuple has each element processed; the same kind is returned.
    - A dict has each value processed (keys are kept); a dict is returned.
    - Other values not present in mapping are returned unchanged.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key; process it as a container below
        pass

    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    return value
