"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import numbers
from collections.abc import Mapping


def _is_number(value):
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _values_match(value, target):
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``data`` is not iterable (or is a string/bytes/mapping)
    or if ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes, Mapping)):
        raise TypeError("data must be a list-like iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be a list-like iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return unique elements of ``data`` in order of first occurrence.

    Works for unhashable elements as well (falls back to equality comparison).
    Raises TypeError if ``data`` is not a list-like iterable.
    """
    if data is None or isinstance(data, (str, bytes, Mapping)):
        raise TypeError("data must be a list-like iterable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be a list-like iterable") from exc

    result = []
    seen_hashable = set()
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against kept items.
            if not any(_values_match(item, kept) for kept in result):
                result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace occurrences of ``target`` with ``replacement``.

    - list  -> new list with each element processed
    - tuple -> new tuple with each element processed
    - dict  -> new dict with each value processed (keys are kept as-is)
    - other -> replacement if the value equals ``target``, else the value itself

    Returns the same kind of structure as the input.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _values_match(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` (old -> new).

    Each element is looked up once in ``mapping`` (no chained replacement).
    Nested lists, tuples and dict values are processed recursively.
    Unhashable elements that cannot be looked up are left unchanged.
    Returns the same kind of structure as the input.
    Raises TypeError if ``mapping`` is not a mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    return _batch_map(data, mapping)


def _lookup(value, mapping):
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    _, new_value = _lookup(data, mapping)
    return new_value
