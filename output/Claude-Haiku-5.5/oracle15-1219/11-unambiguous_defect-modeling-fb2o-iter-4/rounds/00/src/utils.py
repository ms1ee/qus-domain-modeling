"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

import math
import numbers
from collections.abc import Iterable


def _ensure_real_number(value, name):
    """Validate that ``value`` is a real, non-NaN number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def _values_equal(a, b):
    """Equality check that never propagates comparison exceptions."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _check_iterable(data, name="data"):
    """Ensure ``data`` is a non-string iterable."""
    if data is None or isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError(f"{name} must be a non-string iterable, got {type(data).__name__}")


def _transform(data, leaf_fn):
    """Apply ``leaf_fn`` to every leaf value of a nested structure.

    Lists, tuples and dict values are traversed recursively, preserving the
    container kind. Dict keys are left unchanged.
    """
    if isinstance(data, dict):
        return {key: _transform(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, leaf_fn) for item in data]
    if type(data) is tuple:
        return tuple(_transform(item, leaf_fn) for item in data)
    return leaf_fn(data)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_real_number(a, "a")
    _ensure_real_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which ``condition`` is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    _check_iterable(data)
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``."""
    _ensure_real_number(n, "n")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` in order of first appearance.

    Works for both hashable and unhashable elements.
    """
    _check_iterable(data)
    result = []
    seen = set()
    unhashable = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if any(_values_equal(item, existing) for existing in unhashable):
                continue
            unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every leaf equal to ``target`` with ``replacement``.

    ``data`` may be a list, a tuple, a dict (its values are processed, keys are
    kept) or a single value. The same kind of structure is returned.
    """
    return _transform(
        data,
        lambda value: replacement if _values_equal(value, target) else value,
    )


def _normalize_mapping(mapping):
    """Return (pairs, lookup_dict_or_None) for a mapping given as dict or list of pairs."""
    if isinstance(mapping, dict):
        return list(mapping.items()), mapping
    if isinstance(mapping, (list, tuple)):
        pairs = []
        for pair in mapping:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("each mapping entry must be a (old, new) pair")
            pairs.append((pair[0], pair[1]))
        return pairs, None
    raise TypeError(f"mapping must be a dict or a list of pairs, got {type(mapping).__name__}")


def batch_map_replace(data, mapping):
    """Replace leaf values according to ``mapping`` in a single pass.

    ``mapping`` may be a dict ``{old: new}`` or a list of ``(old, new)`` pairs
    (first match wins). ``data`` may be a list, tuple, dict (values processed)
    or a single value. The same kind of structure is returned.
    """
    pairs, lookup = _normalize_mapping(mapping)

    def map_value(value):
        if lookup is not None:
            try:
                if value in lookup:
                    return lookup[value]
            except TypeError:
                return value
            return value
        for old, new in pairs:
            if _values_equal(value, old):
                return new
        return value

    return _transform(data, map_value)
