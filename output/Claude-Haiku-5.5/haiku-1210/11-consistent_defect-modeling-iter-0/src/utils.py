"""Core data processing utilities.

This module implements the Data Processing Module of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from collections import Counter
from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equals(a, b):
    """Safe equality check that never raises (returns False on error)."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    The original input is not modified. Raises TypeError if ``condition``
    is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number. The returned function
    raises TypeError if its argument is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Elements that occur more than once are removed entirely. Works with
    unhashable elements as well (falls back to equality comparison).
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        return [
            item
            for item in items
            if sum(1 for other in items if _equals(item, other)) == 1
        ]


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a tuple, a dict (only values are processed, keys
    are kept as they are) or a single value. The same kind of structure is
    returned. The input is not modified.
    """
    if _equals(data, target):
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
    """Replace elements in ``data`` according to ``mapping`` ({old: new}).

    ``data`` may be a list, a tuple, a dict (only values are processed) or a
    single value. Each element is replaced at most once: replacements are
    not chained, so a new value is never mapped again. Elements without a
    mapping are returned unchanged. The input is not modified.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old: new}")
    return _apply_mapping(data, mapping)


def _apply_mapping(value, mapping):
    for old, new in mapping.items():
        if _equals(value, old):
            return new
    if isinstance(value, list):
        return [_apply_mapping(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_apply_mapping(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _apply_mapping(item, mapping) for key, item in value.items()}
    return value
