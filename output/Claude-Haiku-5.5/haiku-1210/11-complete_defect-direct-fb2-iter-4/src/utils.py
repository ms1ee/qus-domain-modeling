"""Core data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers
from collections.abc import Mapping


def _check_number(value, name="value"):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric inputs.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    return (a > b) - (a < b)


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)) and False:
        raise TypeError("data must be an iterable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function that adds ``n`` to its single argument."""
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element of ``data``,
    keeping the original order. Unhashable elements (e.g. lists, dicts)
    are supported and compared by equality.
    """
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable") from None

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def _same(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - list: returns a new list with each element processed.
    - tuple: returns a new tuple with each element processed.
    - dict: returns a new dict; keys are kept, values are processed.
    - any other value: returns ``replacement`` if it equals ``target``,
      otherwise the value itself.

    The output has the same container kind as the input.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    return replacement if _same(data, target) else data


def _normalize_mapping(mapping):
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError):
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from None


def _lookup(value, mapping):
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return False, value


def _map_value(data, mapping):
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {k: _map_value(v, mapping) for k, v in data.items()}
    found, new_value = _lookup(data, mapping)
    return new_value if found else data


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` (old -> new) in one pass.

    - list / tuple: each element is mapped (nested containers are processed).
    - dict: values are mapped; keys are kept unchanged.
    - single value: returned mapped if present in ``mapping``, else unchanged.

    Each element is looked up exactly once, so replacements are never chained.
    The output has the same container kind as the input.
    """
    normalized = _normalize_mapping(mapping)
    return _map_value(data, normalized)
