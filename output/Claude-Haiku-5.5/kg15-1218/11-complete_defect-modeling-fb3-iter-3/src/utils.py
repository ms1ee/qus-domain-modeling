"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import math
from collections.abc import Callable


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(a, b):
    """Strict equality helper: bools only equal bools, otherwise ``==``."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    try:
        return bool(a == b)
    except Exception:
        return False


def _ensure_iterable(data, name="data"):
    try:
        return iter(data)
    except TypeError as exc:
        raise TypeError(f"{name} must be iterable, got {type(data).__name__}") from exc


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric inputs and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers (int or float)")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition`` is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _ensure_iterable(data)
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create a function ``adder(x)`` that returns ``x + n``."""
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return unique elements of ``data`` in first-occurrence order.

    Works with unhashable elements as well (e.g. lists or dicts).
    """
    items = _ensure_iterable(data)
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_same(item, s) for s in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - list / tuple: a new container of the same kind is returned with items processed.
    - dict: a new dict is returned; keys are kept, values are processed.
    - any other value: returned as ``replacement`` if equal to ``target``, else unchanged.
    """
    if _same(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _lookup(value, mapping):
    """Return (found, new_value) for ``value`` using strict equality against mapping keys."""
    for key, new_value in mapping.items():
        if _same(key, value):
            return True, new_value
    return False, value


def _map_value(value, mapping):
    found, new_value = _lookup(value, mapping)
    if found:
        return new_value
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` (a dict of old -> new).

    Works on a single value, a list/tuple (recursively) or a dict (values processed).
    Returns the same kind of structure as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
