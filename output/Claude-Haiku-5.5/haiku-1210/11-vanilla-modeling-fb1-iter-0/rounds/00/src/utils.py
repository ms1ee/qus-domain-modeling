"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from collections.abc import Iterable, Mapping
from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding bool."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_nan(value):
    return isinstance(value, float) and value != value


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("argument must be a real number")
        return x + n

    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works for unhashable elements too (falls back to equality comparison).
    """
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("data must be a non-string iterable")
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _equals(a, b):
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list / tuple: elements are processed, same kind is returned.
    - dict: values are processed (keys are kept), a dict is returned.
    - any other value: returned as-is or replaced when equal to target.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(v, target, replacement) for v in data)
    return data


def _lookup(value, mapping):
    """Return (found, mapped_value) for value in mapping; handles unhashable values."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, None


def _map_value(value, mapping):
    if isinstance(value, dict):
        return {k: _map_value(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_map_value(v, mapping) for v in value]
    if isinstance(value, tuple):
        found, new = _lookup(value, mapping)
        if found:
            return new
        return tuple(_map_value(v, mapping) for v in value)
    found, new = _lookup(value, mapping)
    return new if found else value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (old -> new).

    - list / tuple: each element is mapped, same kind is returned.
    - dict: values are mapped (keys are kept), a dict is returned.
    - single value: mapped if present in mapping, otherwise returned unchanged.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a mapping (dict-like)")
    return _map_value(data, mapping)
