"""Core data processing functions."""

import math
from collections.abc import Iterable


def _check_number(value, name):
    """Raise TypeError/ValueError unless value is a usable int or float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(
            f"'{name}' must be an int or float, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"'{name}' must not be NaN")


def _ensure_iterable(data, name="data"):
    """Raise TypeError unless data is a non-string, non-mapping iterable."""
    if data is None or isinstance(data, (str, bytes, bytearray, dict)):
        raise TypeError(
            f"'{name}' must be a list-like iterable, got {type(data).__name__}"
        )
    if not isinstance(data, Iterable):
        raise TypeError(
            f"'{name}' must be an iterable, got {type(data).__name__}"
        )


def _values_match(value, target):
    """Equality check that does not treat booleans as integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list with the items for which condition(item) is truthy.

    Raises TypeError if data is not an iterable or condition is not callable.
    """
    _ensure_iterable(data)
    if not callable(condition):
        raise TypeError("'condition' must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n or the later argument x is not a number.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of data, keeping the order of first occurrence.

    Works for unhashable elements (such as lists or dicts) too.
    """
    _ensure_iterable(data)
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _replace(value, target, replacement):
    if _values_match(value, target):
        return replacement
    if isinstance(value, list):
        return [_replace(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace(v, target, replacement) for v in value)
    if isinstance(value, dict):
        return {k: _replace(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    Traverses lists, tuples and dicts (dict values only; keys are kept).
    Returns the same kind of structure that was passed in. A single value
    is returned as replacement if it matches target, otherwise unchanged.
    """
    return _replace(data, target, replacement)


def _batch_replace(value, mapping):
    if isinstance(value, list):
        return [_batch_replace(v, mapping) for v in value]
    if isinstance(value, tuple):
        return tuple(_batch_replace(v, mapping) for v in value)
    if isinstance(value, dict):
        return {k: _batch_replace(v, mapping) for k, v in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of old -> new values.

    Traverses lists, tuples and dicts (dict values only; keys are kept).
    Returns the same kind of structure that was passed in. Raises TypeError
    if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(
            f"'mapping' must be a dict, got {type(mapping).__name__}"
        )
    return _batch_replace(data, mapping)
