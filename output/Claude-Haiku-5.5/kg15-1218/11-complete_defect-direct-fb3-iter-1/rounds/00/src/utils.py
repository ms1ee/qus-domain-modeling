"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping
and replacement.
"""

import math
import numbers


def _is_number(value):
    """Return True for real numbers (int/float), excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects real numbers (int or float)")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number (int or float)")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from ``data`` in first-occurrence order.

    Hashable items are tracked with a set for speed; unhashable items fall back
    to equality comparison against the already collected results.
    Raises TypeError if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality check.
            if item in result:
                continue
        result.append(item)
    return result


def _values_equal(a, b):
    """Equality check that keeps booleans distinct from numbers (1 != True)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _recursive_replace(data, target, replacement):
    if _values_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [_recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(_recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: _recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only values are processed), a tuple, or a
    single value. The returned object has the same kind as ``data``. Containers
    are rebuilt; the input is not modified. The replacement is inserted as-is
    and is not itself recursed into.
    """
    return _recursive_replace(data, target, replacement)


def _lookup(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys in the mapping.
        pass
    return value


def _batch_map_replace(data, mapping):
    if isinstance(data, list):
        return [_batch_map_replace(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map_replace(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map_replace(value, mapping) for key, value in data.items()}
    return _lookup(data, mapping)


def batch_map_replace(data, mapping):
    """Map elements of ``data`` through ``mapping`` (a dict of old -> new).

    ``data`` may be a list, a dict (only values are processed), a tuple, or a
    single value. Every matching leaf element is replaced by its mapped value;
    non-matching elements are kept unchanged. The returned object has the same
    kind as ``data``. Replacement is single-pass, so mapped values are not
    mapped again. Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map_replace(data, mapping)
